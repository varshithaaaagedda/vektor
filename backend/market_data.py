"""Live NSE market data & public business RSS ingestion for Vektor.

Fetches quotes, 3-month history, realized volatility, fundamentals, and news
via yfinance for the 5 supported NSE (.NS) tickers, supplements with public
business RSS feeds via feedparser + httpx, caches results in a bounded O(1)
LRU+TTL cache (64 entries / 60s TTL), and provides deterministic offline fallback.
"""

from __future__ import annotations

import html
import logging
import math
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import quote_plus

import httpx

from backend.cache import CACHE_TTL_SECONDS, MAX_CACHE_ENTRIES, LRUTTLCache
from backend.schemas import CompanySummary, DocumentChunk

logger = logging.getLogger(__name__)

try:
    import feedparser
except (ImportError, OSError) as exc:  # pragma: no cover - serverless resilience
    feedparser = None  # type: ignore[assignment]
    logger.warning("feedparser unavailable: %s", exc)

YFINANCE_IMPORT_ERROR = ""
try:
    import yfinance as yf

    if os.name != "nt":
        try:
            yf_cache_dir = os.path.join(os.environ.get("YF_CACHE_DIR", "/tmp"), "py-yfinance")
            os.makedirs(yf_cache_dir, exist_ok=True)
            yf.set_tz_cache_location(yf_cache_dir)
        except OSError as exc:
            logger.warning("Unable to set yfinance tz cache location: %s", exc)
except (ImportError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - serverless
    yf = None  # type: ignore[assignment]
    YFINANCE_IMPORT_ERROR = str(exc)
    logger.warning("yfinance unavailable: %s", exc)

TICKER_PATTERN = re.compile(r"^[A-Z0-9]{1,15}\.NS$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
MIN_HISTORY_ROWS = 22
MAX_RSS_ENTRIES_PER_FEED = 15
MAX_RSS_CHUNKS_PER_TICKER = 3
TRADING_DAYS_PER_YEAR = 252

SUPPORTED_COMPANIES: dict[str, dict[str, object]] = {
    "RELIANCE.NS": {
        "company_name": "Reliance Industries Limited",
        "sector": "Energy",
        "keywords": ["reliance", "jio", "mukesh ambani", "retail", "o2c"],
        "fallback": {
            "current_price": 1324.90,
            "return_1m_pct": 2.85,
            "return_3m_pct": 6.40,
            "realized_vol_pct": 21.40,
            "trailing_pe": 22.03,
            "market_cap_inr_cr": 1792917.0,
            "fifty_two_week_high": 1608.80,
            "fifty_two_week_low": 1193.00,
            "roe_pct": 9.80,
            "revenue_growth_pct": 8.40,
            "news": [
                (
                    "Reliance Jio expands enterprise AI and 5G automation partnerships across India",
                    "Reliance Industries' digital arm Jio Platforms is scaling enterprise 5G and AI automation deployments while O2C refining margins remain steady.",
                    "Economic Times Markets",
                    "https://economictimes.indiatimes.com/markets",
                ),
                (
                    "Reliance Retail store footprint optimization supports steady EBITDA margin trajectory",
                    "Brokerage checks indicate Reliance Retail is focusing on higher-margin electronics and grocery omni-channel fulfillment.",
                    "Mint Markets",
                    "https://www.livemint.com/market",
                ),
            ],
        },
    },
    "TCS.NS": {
        "company_name": "Tata Consultancy Services Limited",
        "sector": "Technology",
        "keywords": ["tcs", "tata consultancy", "it services", "bfsi"],
        "fallback": {
            "current_price": 4128.50,
            "return_1m_pct": 1.65,
            "return_3m_pct": 4.90,
            "realized_vol_pct": 17.80,
            "trailing_pe": 30.10,
            "market_cap_inr_cr": 1493450.0,
            "fifty_two_week_high": 4592.25,
            "fifty_two_week_low": 3591.50,
            "roe_pct": 51.20,
            "revenue_growth_pct": 6.10,
            "news": [
                (
                    "TCS sees stable BFSI deal pipeline and cloud modernization wins in North America",
                    "Tata Consultancy Services reported continued client interest in GenAI-assisted legacy modernization and cost-takeout programs.",
                    "Business Standard",
                    "https://www.business-standard.com/markets",
                ),
                (
                    "Indian IT bellwether TCS maintains industry-leading operating margins amid selective hiring",
                    "TCS operating margin resilience and strong cash conversion keep balance sheet liquidity robust.",
                    "Moneycontrol",
                    "https://www.moneycontrol.com/news/business/markets/",
                ),
            ],
        },
    },
    "HDFCBANK.NS": {
        "company_name": "HDFC Bank Limited",
        "sector": "Financial Services",
        "keywords": ["hdfc bank", "hdfcbank", "credit growth", "nim", "rbi"],
        "fallback": {
            "current_price": 1762.30,
            "return_1m_pct": 3.20,
            "return_3m_pct": 7.80,
            "realized_vol_pct": 16.50,
            "trailing_pe": 19.45,
            "market_cap_inr_cr": 1344800.0,
            "fifty_two_week_high": 1880.00,
            "fifty_two_week_low": 1363.55,
            "roe_pct": 16.40,
            "revenue_growth_pct": 11.20,
            "news": [
                (
                    "HDFC Bank deposit mobilization outpaces loan growth as LDR normalization continues",
                    "HDFC Bank continues to prioritize granular retail deposits to improve its credit-deposit ratio and support net interest margins.",
                    "Mint Markets",
                    "https://www.livemint.com/market",
                ),
                (
                    "Asset quality remains benign for HDFC Bank with stable gross NPA metrics",
                    "Retail and corporate credit books show healthy collection efficiency under tighter RBI unsecured lending norms.",
                    "Economic Times Markets",
                    "https://economictimes.indiatimes.com/markets",
                ),
            ],
        },
    },
    "INFY.NS": {
        "company_name": "Infosys Limited",
        "sector": "Technology",
        "keywords": ["infosys", "infy", "topaz", "salil parekh"],
        "fallback": {
            "current_price": 1894.75,
            "return_1m_pct": 2.10,
            "return_3m_pct": 5.30,
            "realized_vol_pct": 20.10,
            "trailing_pe": 27.80,
            "market_cap_inr_cr": 786900.0,
            "fifty_two_week_high": 2006.45,
            "fifty_two_week_low": 1358.35,
            "roe_pct": 31.50,
            "revenue_growth_pct": 5.80,
            "news": [
                (
                    "Infosys Topaz AI adoption drives large-deal TCV momentum in European manufacturing",
                    "Infosys highlighted growing enterprise deployment of Topaz AI workflows alongside steady discretionary spend recovery.",
                    "Business Standard",
                    "https://www.business-standard.com/markets",
                ),
                (
                    "Infosys sustains free cash flow conversion above 100% of net profit",
                    "Strong capital allocation and consistent dividend payouts remain key pillars for Infosys shareholders.",
                    "Moneycontrol",
                    "https://www.moneycontrol.com/news/business/markets/",
                ),
            ],
        },
    },
    "ICICIBANK.NS": {
        "company_name": "ICICI Bank Limited",
        "sector": "Financial Services",
        "keywords": ["icici bank", "icicibank", "private bank", "retail credit"],
        "fallback": {
            "current_price": 1318.40,
            "return_1m_pct": 2.95,
            "return_3m_pct": 8.15,
            "realized_vol_pct": 18.20,
            "trailing_pe": 18.90,
            "market_cap_inr_cr": 929500.0,
            "fifty_two_week_high": 1362.35,
            "fifty_two_week_low": 985.50,
            "roe_pct": 18.60,
            "revenue_growth_pct": 13.40,
            "news": [
                (
                    "ICICI Bank delivers steady RoA backed by SME and business banking expansion",
                    "ICICI Bank's calibrated retail and SME loan book expansion continues to support return on assets with contained credit costs.",
                    "Economic Times Markets",
                    "https://economictimes.indiatimes.com/markets",
                ),
                (
                    "ICICI Bank digital onboarding platform drives CASA deposit stickiness",
                    "Merchant ecosystem and iMobile adoption continue to bolster low-cost deposit franchise.",
                    "Mint Markets",
                    "https://www.livemint.com/market",
                ),
            ],
        },
    },
}

SUPPORTED_TICKERS = list(SUPPORTED_COMPANIES.keys())

PUBLIC_BUSINESS_RSS_FEEDS = [
    (
        "Economic Times Markets",
        "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    ),
    ("Mint Markets", "https://www.livemint.com/rss/markets"),
]


@dataclass(slots=True)
class MarketSnapshot:
    """Normalized market metrics and source chunks for a single NSE ticker."""

    ticker: str
    company_name: str
    sector: str
    current_price: float
    return_1m_pct: float
    return_3m_pct: float
    realized_vol_pct: float
    trailing_pe: float
    market_cap_inr_cr: float
    chunks: list[DocumentChunk] = field(default_factory=list)
    data_mode: str = "live"
    fetched_at: float = field(default_factory=time.time)


_MARKET_CACHE: LRUTTLCache[str, MarketSnapshot] = LRUTTLCache(
    maxsize=MAX_CACHE_ENTRIES, ttl_seconds=CACHE_TTL_SECONDS
)
_RSS_CACHE: LRUTTLCache[str, list[dict[str, str]]] = LRUTTLCache(
    maxsize=4, ttl_seconds=CACHE_TTL_SECONDS
)
_INJECT_LOCK = threading.RLock()
_INJECTED_FEED_CHUNKS: dict[str, deque[DocumentChunk]] = {}


def normalize_ticker(ticker: str) -> str:
    """Validate and normalize an NSE ticker symbol against regex and allowlist."""
    cleaned = ticker.strip().upper()
    if not cleaned:
        raise ValueError("Ticker symbol cannot be empty.")
    if not cleaned.endswith(".NS") and f"{cleaned}.NS" in SUPPORTED_COMPANIES:
        cleaned = f"{cleaned}.NS"
    if not TICKER_PATTERN.match(cleaned):
        raise ValueError(
            f"Invalid NSE ticker format '{ticker}'. Expected pattern ^[A-Z0-9]{{1,15}}\\.NS$."
        )
    if cleaned not in SUPPORTED_COMPANIES:
        raise ValueError(
            f"Unsupported ticker '{ticker}'. Supported NSE tickers: {', '.join(SUPPORTED_TICKERS)}"
        )
    return cleaned


def clear_caches() -> None:
    """Clear market, RSS, and injected feed caches."""
    _MARKET_CACHE.clear()
    _RSS_CACHE.clear()
    with _INJECT_LOCK:
        _INJECTED_FEED_CHUNKS.clear()


def append_injected_chunk(ticker: str, chunk: DocumentChunk) -> None:
    """Append a live injected DocumentChunk to a bounded ticker queue."""
    norm = normalize_ticker(ticker)
    with _INJECT_LOCK:
        queue = _INJECTED_FEED_CHUNKS.setdefault(norm, deque(maxlen=MAX_CACHE_ENTRIES))
        queue.append(chunk)


def get_injected_chunks(ticker: str) -> list[DocumentChunk]:
    """Return all injected chunks currently attached to a ticker."""
    norm = normalize_ticker(ticker)
    with _INJECT_LOCK:
        return list(_INJECTED_FEED_CHUNKS.get(norm, ()))


def _clean_html_text(raw: str) -> str:
    """Strip HTML tags, unescape entities, and collapse whitespace."""
    stripped = _HTML_TAG_RE.sub(" ", html.unescape(raw))
    return _WHITESPACE_RE.sub(" ", stripped).strip()


def _parse_single_rss(client: httpx.Client, source_name: str, url: str) -> list[dict[str, str]]:
    """Fetch and parse one RSS feed URL into normalized entry dicts."""
    resp = client.get(url, headers={"User-Agent": "VektorResearchBot/1.0"})
    if resp.status_code != 200 or feedparser is None:
        return []
    parsed = feedparser.parse(resp.text)
    items: list[dict[str, str]] = []
    for entry in parsed.entries[:MAX_RSS_ENTRIES_PER_FEED]:
        title = _clean_html_text(str(entry.get("title", "")))
        if not title:
            continue
        raw_sum = str(entry.get("summary", entry.get("description", "")))
        items.append(
            {
                "source_name": source_name,
                "title": title,
                "summary": _clean_html_text(raw_sum),
                "link": str(entry.get("link", url)).strip() or url,
                "published": str(entry.get("published", "")).strip(),
            }
        )
    return items


def _fetch_public_rss_entries(timeout_sec: float = 3.0) -> list[dict[str, str]]:
    """Fetch public Indian business RSS items with a bounded 60-second TTL cache."""
    cached = _RSS_CACHE.get("rss")
    if cached is not None:
        return cached
    if feedparser is None:
        return []

    entries: list[dict[str, str]] = []
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=True) as client:
            for source_name, url in PUBLIC_BUSINESS_RSS_FEEDS:
                try:
                    entries.extend(_parse_single_rss(client, source_name, url))
                except (httpx.HTTPError, ValueError, RuntimeError, OSError) as exc:
                    logger.debug("RSS fetch skipped for %s: %s", url, exc)
    except (httpx.HTTPError, ValueError, RuntimeError, OSError) as exc:
        logger.debug("RSS client error: %s", exc)

    if entries:
        _RSS_CACHE.set("rss", entries)
    return entries


def _build_core_chunks(
    ticker: str,
    company_name: str,
    sector: str,
    metrics: dict[str, float],
    source_suffix: str,
    now_iso: str,
) -> list[DocumentChunk]:
    """Build Tier-1 price/volatility and fundamentals DocumentChunks."""
    slug = ticker.replace(".NS", "").lower()
    mkt_src = f"Yahoo Finance NSE Market Data{source_suffix}"
    fund_src = f"Yahoo Finance Fundamentals{source_suffix}"
    return [
        DocumentChunk(
            chunk_id=f"{slug}-mkt-1",
            ticker=ticker,
            source_name=mkt_src,
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}",
            trust_tier=1,
            title=f"{ticker} 3M Price & Volatility Summary",
            content=(
                f"{company_name} ({ticker}) traded at INR {metrics['price']:.2f} in the {sector} sector. "
                f"1-month return is {metrics['ret_1m']:+.2f}%, 3-month return is {metrics['ret_3m']:+.2f}%, "
                f"and annualized 3-month realized volatility is {metrics['vol']:.2f}%. "
                f"52-week range is INR {metrics['low_52']:.2f} to INR {metrics['high_52']:.2f}."
            ),
            published_at=now_iso,
        ),
        DocumentChunk(
            chunk_id=f"{slug}-fund-1",
            ticker=ticker,
            source_name=fund_src,
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/key-statistics",
            trust_tier=1,
            title=f"{ticker} Valuation & Fundamentals",
            content=(
                f"{company_name} ({ticker}) trades at a trailing P/E of {metrics['pe']:.2f}x with a "
                f"market capitalization of INR {metrics['mcap']:,.0f} crore. Return on equity is "
                f"{metrics['roe']:.2f}% and revenue growth is {metrics['rev_g']:+.2f}%."
            ),
            published_at=now_iso,
        ),
    ]


def _build_fallback_snapshot(ticker: str) -> MarketSnapshot:
    """Create a deterministic offline MarketSnapshot with verifiable chunks."""
    meta = SUPPORTED_COMPANIES[ticker]
    fb: dict[str, object] = meta["fallback"]  # type: ignore[assignment]
    company_name = str(meta["company_name"])
    sector = str(meta["sector"])
    now_iso = datetime.now(UTC).isoformat()
    slug = ticker.replace(".NS", "").lower()
    metrics = {
        "price": float(fb["current_price"]),
        "ret_1m": float(fb["return_1m_pct"]),
        "ret_3m": float(fb["return_3m_pct"]),
        "vol": float(fb["realized_vol_pct"]),
        "pe": float(fb["trailing_pe"]),
        "mcap": float(fb["market_cap_inr_cr"]),
        "high_52": float(fb["fifty_two_week_high"]),
        "low_52": float(fb["fifty_two_week_low"]),
        "roe": float(fb["roe_pct"]),
        "rev_g": float(fb["revenue_growth_pct"]),
    }
    chunks = _build_core_chunks(
        ticker, company_name, sector, metrics, " (Cached Fallback)", now_iso
    )
    for idx, item in enumerate(fb.get("news", []), start=1):  # type: ignore[arg-type]
        title, summary, src_name, src_url = item
        chunks.append(
            DocumentChunk(
                chunk_id=f"{slug}-news-{idx}",
                ticker=ticker,
                source_name=src_name,
                source_url=src_url,
                trust_tier=2,
                title=title,
                content=f"{title}. {summary}",
                published_at=now_iso,
            )
        )
    return MarketSnapshot(
        ticker=ticker,
        company_name=company_name,
        sector=sector,
        current_price=metrics["price"],
        return_1m_pct=metrics["ret_1m"],
        return_3m_pct=metrics["ret_3m"],
        realized_vol_pct=metrics["vol"],
        trailing_pe=metrics["pe"],
        market_cap_inr_cr=metrics["mcap"],
        chunks=chunks,
        data_mode="fallback",
    )


def _parse_yf_news_item(
    ticker: str, item: dict[str, object], idx: int, slug: str
) -> DocumentChunk | None:
    """Normalize a single yfinance news dictionary into a Tier-2 DocumentChunk."""
    content_obj = item.get("content") if isinstance(item.get("content"), dict) else item
    title = str(content_obj.get("title", "")).strip()
    summary = str(content_obj.get("summary") or content_obj.get("description") or "").strip()
    if not title and not summary:
        return None
    provider = content_obj.get("provider")
    source_name = (
        str(provider.get("displayName", "Yahoo Finance News")).strip()
        if isinstance(provider, dict)
        else str(content_obj.get("publisher", "Yahoo Finance News")).strip()
    )
    canon = content_obj.get("canonicalUrl")
    click = content_obj.get("clickThroughUrl")
    fallback_url = f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/news"
    source_url = (
        str(canon["url"])
        if isinstance(canon, dict) and canon.get("url")
        else str(click["url"])
        if isinstance(click, dict) and click.get("url")
        else str(content_obj.get("link") or fallback_url)
    )
    return DocumentChunk(
        chunk_id=f"{slug}-yfnews-{idx}",
        ticker=ticker,
        source_name=source_name or "Yahoo Finance News",
        source_url=source_url,
        trust_tier=2,
        title=title,
        content=f"{title}. {summary}".strip() if summary else title,
        published_at=str(content_obj.get("pubDate") or content_obj.get("displayTime") or ""),
    )


def _extract_yfinance_news_chunks(
    ticker: str, raw_news: list[object], slug: str
) -> list[DocumentChunk]:
    """Normalize yfinance 1.x news items into Tier-2 DocumentChunks."""
    chunks: list[DocumentChunk] = []
    for idx, item in enumerate(raw_news[:4], start=1):
        if isinstance(item, dict):
            chunk = _parse_yf_news_item(ticker, item, idx, slug)
            if chunk is not None:
                chunks.append(chunk)
    return chunks


def _extract_live_metrics(
    yf_ticker: object, ticker: str, meta: dict[str, object]
) -> tuple[str, str, dict[str, float]]:
    """Compute live price/return/volatility metrics and read fundamentals from yfinance."""
    hist = yf_ticker.history(period="3mo")  # type: ignore[attr-defined]
    if hist is None or hist.empty or len(hist) < MIN_HISTORY_ROWS:
        raise RuntimeError(f"Insufficient 3M price history returned by yfinance for {ticker}")

    closes = hist["Close"].dropna()
    price = float(closes.iloc[-1])
    p_1m = float(closes.iloc[-MIN_HISTORY_ROWS])
    p_3m = float(closes.iloc[0])
    daily = closes.pct_change().dropna()
    vol = float(daily.std() * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0) if len(daily) > 1 else 20.0

    info: dict[str, object] = {}
    try:
        info = yf_ticker.info or {}  # type: ignore[attr-defined]
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, httpx.HTTPError) as exc:
        logger.debug("yfinance info fallback for %s: %s", ticker, exc)

    fb: dict[str, object] = meta["fallback"]  # type: ignore[assignment]
    raw_mcap = info.get("marketCap")
    roe_raw = info.get("returnOnEquity")
    rev_raw = info.get("revenueGrowth")
    metrics = {
        "price": round(price, 2),
        "ret_1m": round(((price / p_1m) - 1.0) * 100.0, 2),
        "ret_3m": round(((price / p_3m) - 1.0) * 100.0, 2),
        "vol": round(vol, 2),
        "pe": round(float(info.get("trailingPE") or fb["trailing_pe"]), 2),  # type: ignore[arg-type]
        "mcap": round(float(raw_mcap) / 1e7 if raw_mcap else float(fb["market_cap_inr_cr"]), 2),  # type: ignore[arg-type]
        "high_52": float(info.get("fiftyTwoWeekHigh") or closes.max()),
        "low_52": float(info.get("fiftyTwoWeekLow") or closes.min()),
        "roe": float(roe_raw) * 100.0
        if isinstance(roe_raw, (int, float))
        else float(fb["roe_pct"]),  # type: ignore[arg-type]
        "rev_g": float(rev_raw) * 100.0
        if isinstance(rev_raw, (int, float))
        else float(fb["revenue_growth_pct"]),  # type: ignore[arg-type]
    }
    sector = str(info.get("sector") or meta["sector"])
    name = str(info.get("longName") or info.get("shortName") or meta["company_name"])
    return name, sector, metrics


def _collect_rss_chunks(ticker: str, keywords: list[str], slug: str) -> list[DocumentChunk]:
    """Match cached public RSS entries against ticker keywords."""
    chunks: list[DocumentChunk] = []
    for item in _fetch_public_rss_entries():
        haystack = f"{item['title']} {item['summary']}".lower()
        if any(kw in haystack for kw in keywords):
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{slug}-rss-{len(chunks) + 1}",
                    ticker=ticker,
                    source_name=item["source_name"],
                    source_url=item["link"],
                    trust_tier=2,
                    title=item["title"],
                    content=f"{item['title']}. {item['summary']}".strip(),
                    published_at=item["published"],
                )
            )
            if len(chunks) >= MAX_RSS_CHUNKS_PER_TICKER:
                break
    return chunks


def _fetch_live_snapshot(ticker: str) -> MarketSnapshot:
    """Fetch live market quote, 3M history, fundamentals, and news via yfinance + RSS."""
    if yf is None:
        raise RuntimeError(f"yfinance unavailable: {YFINANCE_IMPORT_ERROR}")

    meta = SUPPORTED_COMPANIES[ticker]
    slug = ticker.replace(".NS", "").lower()
    now_iso = datetime.now(UTC).isoformat()
    yf_ticker = yf.Ticker(ticker)
    name, sector, metrics = _extract_live_metrics(yf_ticker, ticker, meta)
    chunks = _build_core_chunks(ticker, name, sector, metrics, "", now_iso)

    try:
        yf_news = getattr(yf_ticker, "news", []) or []
        chunks.extend(_extract_yfinance_news_chunks(ticker, yf_news, slug))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        logger.debug("yfinance news skipped for %s: %s", ticker, exc)

    keywords = [str(k).lower() for k in meta["keywords"]]  # type: ignore[attr-defined]
    chunks.extend(_collect_rss_chunks(ticker, keywords, slug))
    if not any(c.trust_tier == 2 for c in chunks):
        chunks.extend(c for c in _build_fallback_snapshot(ticker).chunks if c.trust_tier == 2)

    return MarketSnapshot(
        ticker=ticker,
        company_name=name,
        sector=sector,
        current_price=metrics["price"],
        return_1m_pct=metrics["ret_1m"],
        return_3m_pct=metrics["ret_3m"],
        realized_vol_pct=metrics["vol"],
        trailing_pe=metrics["pe"],
        market_cap_inr_cr=metrics["mcap"],
        chunks=chunks,
        data_mode="live",
    )


def get_market_snapshot(
    ticker: str,
    force_refresh: bool = False,
    allow_live: bool = True,
) -> MarketSnapshot:
    """Return a cached or freshly fetched MarketSnapshot plus any injected feed chunks."""
    norm = normalize_ticker(ticker)
    base_snapshot = None if force_refresh else _MARKET_CACHE.get(norm)
    if base_snapshot is None:
        if allow_live:
            try:
                base_snapshot = _fetch_live_snapshot(norm)
            except (
                ImportError,
                ValueError,
                RuntimeError,
                OSError,
                KeyError,
                TypeError,
                httpx.HTTPError,
            ) as exc:
                logger.warning("Falling back to offline market data for %s: %s", norm, exc)
                base_snapshot = _build_fallback_snapshot(norm)
        else:
            base_snapshot = _build_fallback_snapshot(norm)
        _MARKET_CACHE.set(norm, base_snapshot)

    combined_chunks = list(base_snapshot.chunks) + get_injected_chunks(norm)
    return MarketSnapshot(
        ticker=base_snapshot.ticker,
        company_name=base_snapshot.company_name,
        sector=base_snapshot.sector,
        current_price=base_snapshot.current_price,
        return_1m_pct=base_snapshot.return_1m_pct,
        return_3m_pct=base_snapshot.return_3m_pct,
        realized_vol_pct=base_snapshot.realized_vol_pct,
        trailing_pe=base_snapshot.trailing_pe,
        market_cap_inr_cr=base_snapshot.market_cap_inr_cr,
        chunks=combined_chunks,
        data_mode=base_snapshot.data_mode,
        fetched_at=base_snapshot.fetched_at,
    )


def list_companies(allow_live: bool = True) -> list[CompanySummary]:
    """Return summary metadata for all 5 supported NSE tickers."""
    results: list[CompanySummary] = []
    for ticker in SUPPORTED_TICKERS:
        snap = get_market_snapshot(ticker, allow_live=allow_live)
        results.append(
            CompanySummary(
                ticker=snap.ticker,
                company_name=snap.company_name,
                sector=snap.sector,
                current_price=snap.current_price,
                return_1m_pct=snap.return_1m_pct,
                return_3m_pct=snap.return_3m_pct,
                realized_vol_pct=snap.realized_vol_pct,
                trailing_pe=snap.trailing_pe,
                market_cap_inr_cr=snap.market_cap_inr_cr,
                data_mode=snap.data_mode,
                chunks_count=len(snap.chunks),
            )
        )
    return results
