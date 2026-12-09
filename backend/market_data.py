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


_MARKET_CACHE: LRUTTLCache[str, MarketSnapshot] = LRUTTLCache(MAX_CACHE_ENTRIES, CACHE_TTL_SECONDS)
_RSS_CACHE: LRUTTLCache[str, list[dict[str, str]]] = LRUTTLCache(4, CACHE_TTL_SECONDS)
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
        raise ValueError(f"Invalid NSE ticker format '{ticker}'. Expected ^[A-Z0-9]{{1,15}}\\.NS$.")
    if cleaned not in SUPPORTED_COMPANIES:
        raise ValueError(
            f"Unsupported ticker '{ticker}'. Supported: {', '.join(SUPPORTED_TICKERS)}"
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
        _INJECTED_FEED_CHUNKS.setdefault(norm, deque(maxlen=MAX_CACHE_ENTRIES)).append(chunk)


def get_injected_chunks(ticker: str) -> list[DocumentChunk]:
    """Return all injected chunks currently attached to a ticker."""
    norm = normalize_ticker(ticker)
    with _INJECT_LOCK:
        return list(_INJECTED_FEED_CHUNKS.get(norm, ()))


def _clean_html_text(raw: str) -> str:
    """Strip HTML tags, unescape entities, and collapse whitespace."""
    return _WHITESPACE_RE.sub(" ", _HTML_TAG_RE.sub(" ", html.unescape(raw))).strip()


def _parse_single_rss(client: httpx.Client, source_name: str, url: str) -> list[dict[str, str]]:
    """Fetch and parse one RSS feed URL into normalized entry dicts."""
    resp = client.get(url, headers={"User-Agent": "VektorResearchBot/1.0"})
    if resp.status_code != 200 or feedparser is None:
        return []
    items: list[dict[str, str]] = []
    for entry in feedparser.parse(resp.text).entries[:MAX_RSS_ENTRIES_PER_FEED]:
        title = _clean_html_text(str(entry.get("title", "")))
        if not title:
            continue
        items.append(
            {
                "source_name": source_name,
                "title": title,
                "summary": _clean_html_text(
                    str(entry.get("summary", entry.get("description", "")))
                ),
                "link": str(entry.get("link", url)).strip() or url,
                "published": str(entry.get("published", "")).strip(),
            }
        )
    return items


def _fetch_public_rss_entries(timeout_sec: float = 3.0) -> list[dict[str, str]]:
    """Fetch public Indian business RSS items with a bounded 60-second TTL cache."""
    cached = _RSS_CACHE.get("rss")
    if cached is not None or feedparser is None:
        return cached or []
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


def _build_market_chunk(
    ticker: str, name: str, sector: str, m: dict[str, float], suffix: str, now_iso: str
) -> DocumentChunk:
    """Build Tier-1 price and volatility summary DocumentChunk."""
    slug = ticker.replace(".NS", "").lower()
    return DocumentChunk(
        chunk_id=f"{slug}-mkt-1",
        ticker=ticker,
        source_name=f"Yahoo Finance NSE Market Data{suffix}",
        source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}",
        trust_tier=1,
        title=f"{ticker} 3M Price & Volatility Summary",
        content=(
            f"{name} ({ticker}) traded at INR {m['price']:.2f} in the {sector} sector. "
            f"1-month return is {m['ret_1m']:+.2f}%, 3-month return is {m['ret_3m']:+.2f}%, and "
            f"annualized 3-month realized volatility is {m['vol']:.2f}%. 52-week range is INR {m['low_52']:.2f} to INR {m['high_52']:.2f}."
        ),
        published_at=now_iso,
    )


def _build_fundamental_chunk(
    ticker: str, name: str, m: dict[str, float], suffix: str, now_iso: str
) -> DocumentChunk:
    """Build Tier-1 valuation and fundamental ratios DocumentChunk."""
    slug = ticker.replace(".NS", "").lower()
    return DocumentChunk(
        chunk_id=f"{slug}-fund-1",
        ticker=ticker,
        source_name=f"Yahoo Finance Fundamentals{suffix}",
        source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/key-statistics",
        trust_tier=1,
        title=f"{ticker} Valuation & Fundamentals",
        content=(
            f"{name} ({ticker}) trades at a trailing P/E of {m['pe']:.2f}x with a market capitalization "
            f"of INR {m['mcap']:,.0f} crore. Return on equity is {m['roe']:.2f}% and revenue growth is {m['rev_g']:+.2f}%."
        ),
        published_at=now_iso,
    )


def _build_core_chunks(
    ticker: str, name: str, sector: str, m: dict[str, float], suffix: str, now_iso: str
) -> list[DocumentChunk]:
    """Build Tier-1 price/volatility and fundamentals DocumentChunks."""
    return [
        _build_market_chunk(ticker, name, sector, m, suffix, now_iso),
        _build_fundamental_chunk(ticker, name, m, suffix, now_iso),
    ]


def _fallback_metrics(fb: dict[str, object]) -> dict[str, float]:
    """Extract normalized float metrics dictionary from static fallback config."""
    return {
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


def _fallback_news_chunks(
    ticker: str, slug: str, news: list[object], now_iso: str
) -> list[DocumentChunk]:
    """Build Tier-2 news chunks from static fallback tuples."""
    return [
        DocumentChunk(
            chunk_id=f"{slug}-news-{i}",
            ticker=ticker,
            source_name=src,
            source_url=url,
            trust_tier=2,
            title=title,
            content=f"{title}. {summary}",
            published_at=now_iso,
        )
        for i, (title, summary, src, url) in enumerate(news, start=1)  # type: ignore[misc]
    ]


def _build_fallback_snapshot(ticker: str) -> MarketSnapshot:
    """Create a deterministic offline MarketSnapshot with verifiable chunks."""
    meta = SUPPORTED_COMPANIES[ticker]
    fb: dict[str, object] = meta["fallback"]  # type: ignore[assignment]
    name, sector = str(meta["company_name"]), str(meta["sector"])
    now_iso, slug = datetime.now(UTC).isoformat(), ticker.replace(".NS", "").lower()
    m = _fallback_metrics(fb)
    chunks = _build_core_chunks(ticker, name, sector, m, " (Cached Fallback)", now_iso)
    chunks.extend(_fallback_news_chunks(ticker, slug, fb.get("news", []), now_iso))  # type: ignore[arg-type]
    return MarketSnapshot(
        ticker=ticker,
        company_name=name,
        sector=sector,
        current_price=m["price"],
        return_1m_pct=m["ret_1m"],
        return_3m_pct=m["ret_3m"],
        realized_vol_pct=m["vol"],
        trailing_pe=m["pe"],
        market_cap_inr_cr=m["mcap"],
        chunks=chunks,
        data_mode="fallback",
    )


def _resolve_yf_url(content_obj: dict[str, object], ticker: str) -> str:
    """Extract canonical article URL from a yfinance news object."""
    canon, click = content_obj.get("canonicalUrl"), content_obj.get("clickThroughUrl")
    fallback = f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/news"
    if isinstance(canon, dict) and canon.get("url"):
        return str(canon["url"])
    if isinstance(click, dict) and click.get("url"):
        return str(click["url"])
    return str(content_obj.get("link") or fallback)


def _parse_yf_news_item(
    ticker: str, item: dict[str, object], idx: int, slug: str
) -> DocumentChunk | None:
    """Normalize a single yfinance news dictionary into a Tier-2 DocumentChunk."""
    obj = item.get("content") if isinstance(item.get("content"), dict) else item
    title = str(obj.get("title", "")).strip()
    summary = str(obj.get("summary") or obj.get("description") or "").strip()
    if not title and not summary:
        return None
    provider = obj.get("provider")
    src = (
        str(provider.get("displayName", "Yahoo Finance News")).strip()
        if isinstance(provider, dict)
        else str(obj.get("publisher", "Yahoo Finance News")).strip()
    )
    return DocumentChunk(
        chunk_id=f"{slug}-yfnews-{idx}",
        ticker=ticker,
        source_name=src or "Yahoo Finance News",
        source_url=_resolve_yf_url(obj, ticker),
        trust_tier=2,
        title=title,
        content=f"{title}. {summary}".strip() if summary else title,
        published_at=str(obj.get("pubDate") or obj.get("displayTime") or ""),
    )


def _extract_yfinance_news_chunks(
    ticker: str, raw_news: list[object], slug: str
) -> list[DocumentChunk]:
    """Normalize yfinance 1.x news items into Tier-2 DocumentChunks."""
    parsed = (
        _parse_yf_news_item(ticker, it, i, slug)
        for i, it in enumerate(raw_news[:4], 1)
        if isinstance(it, dict)
    )
    return [c for c in parsed if c is not None]


def _compute_price_stats(
    yf_ticker: object, ticker: str
) -> tuple[float, float, float, float, float, float]:
    """Compute price, 1M/3M returns, annualized vol, and 52W high/low from 3M history."""
    hist = yf_ticker.history(period="3mo")  # type: ignore[attr-defined]
    if hist is None or hist.empty or len(hist) < MIN_HISTORY_ROWS:
        raise RuntimeError(f"Insufficient 3M price history returned by yfinance for {ticker}")
    closes = hist["Close"].dropna()
    price, p_1m, p_3m = (
        float(closes.iloc[-1]),
        float(closes.iloc[-MIN_HISTORY_ROWS]),
        float(closes.iloc[0]),
    )
    daily = closes.pct_change().dropna()
    vol = float(daily.std() * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0) if len(daily) > 1 else 20.0
    return (
        round(price, 2),
        round(((price / p_1m) - 1.0) * 100.0, 2),
        round(((price / p_3m) - 1.0) * 100.0, 2),
        round(vol, 2),
        float(closes.max()),
        float(closes.min()),
    )


def _pct_or_fallback(raw: object, fallback_val: object) -> float:
    """Convert decimal ratio to percentage or return float fallback."""
    return float(raw) * 100.0 if isinstance(raw, (int, float)) else float(fallback_val)  # type: ignore[arg-type]


def _build_metrics_dict(
    stats: tuple[float, float, float, float, float, float],
    info: dict[str, object],
    fb: dict[str, object],
) -> dict[str, float]:
    """Merge computed price statistics with fundamental valuation ratios."""
    price, ret_1m, ret_3m, vol, c_max, c_min = stats
    raw_mcap = info.get("marketCap")
    mcap = round(float(raw_mcap) / 1e7 if raw_mcap else float(fb["market_cap_inr_cr"]), 2)  # type: ignore[arg-type]
    return {
        "price": price,
        "ret_1m": ret_1m,
        "ret_3m": ret_3m,
        "vol": vol,
        "pe": round(float(info.get("trailingPE") or fb["trailing_pe"]), 2),  # type: ignore[arg-type]
        "mcap": mcap,
        "high_52": float(info.get("fiftyTwoWeekHigh") or c_max),
        "low_52": float(info.get("fiftyTwoWeekLow") or c_min),
        "roe": _pct_or_fallback(info.get("returnOnEquity"), fb["roe_pct"]),
        "rev_g": _pct_or_fallback(info.get("revenueGrowth"), fb["revenue_growth_pct"]),
    }


def _extract_live_metrics(
    yf_ticker: object, ticker: str, meta: dict[str, object]
) -> tuple[str, str, dict[str, float]]:
    """Compute live price/return/volatility metrics and read fundamentals from yfinance."""
    stats = _compute_price_stats(yf_ticker, ticker)
    info: dict[str, object] = {}
    try:
        info = yf_ticker.info or {}  # type: ignore[attr-defined]
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, httpx.HTTPError) as exc:
        logger.debug("yfinance info fallback for %s: %s", ticker, exc)
    metrics = _build_metrics_dict(stats, info, meta["fallback"])  # type: ignore[arg-type]
    name = str(info.get("longName") or info.get("shortName") or meta["company_name"])
    return name, str(info.get("sector") or meta["sector"]), metrics


def _collect_rss_chunks(ticker: str, keywords: list[str], slug: str) -> list[DocumentChunk]:
    """Match cached public RSS entries against ticker keywords."""
    chunks: list[DocumentChunk] = []
    for item in _fetch_public_rss_entries():
        if any(kw in f"{item['title']} {item['summary']}".lower() for kw in keywords):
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


def _gather_news_chunks(
    yf_ticker: object, ticker: str, meta: dict[str, object], slug: str
) -> list[DocumentChunk]:
    """Gather Tier-2 news chunks from yfinance and public RSS with fallback guarantee."""
    chunks: list[DocumentChunk] = []
    try:
        chunks.extend(
            _extract_yfinance_news_chunks(ticker, getattr(yf_ticker, "news", []) or [], slug)
        )
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        logger.debug("yfinance news skipped for %s: %s", ticker, exc)
    chunks.extend(_collect_rss_chunks(ticker, [str(k).lower() for k in meta["keywords"]], slug))  # type: ignore[attr-defined]
    if not chunks:
        chunks.extend(c for c in _build_fallback_snapshot(ticker).chunks if c.trust_tier == 2)
    return chunks


def _fetch_live_snapshot(ticker: str) -> MarketSnapshot:
    """Fetch live market quote, 3M history, fundamentals, and news via yfinance + RSS."""
    if yf is None:
        raise RuntimeError(f"yfinance unavailable: {YFINANCE_IMPORT_ERROR}")
    meta, slug = SUPPORTED_COMPANIES[ticker], ticker.replace(".NS", "").lower()
    yf_ticker = yf.Ticker(ticker)
    name, sector, m = _extract_live_metrics(yf_ticker, ticker, meta)
    core = _build_core_chunks(ticker, name, sector, m, "", datetime.now(UTC).isoformat())
    chunks = core + _gather_news_chunks(yf_ticker, ticker, meta, slug)
    return MarketSnapshot(
        ticker=ticker,
        company_name=name,
        sector=sector,
        current_price=m["price"],
        return_1m_pct=m["ret_1m"],
        return_3m_pct=m["ret_3m"],
        realized_vol_pct=m["vol"],
        trailing_pe=m["pe"],
        market_cap_inr_cr=m["mcap"],
        chunks=chunks,
        data_mode="live",
    )


def _load_base_snapshot(norm: str, force_refresh: bool, allow_live: bool) -> MarketSnapshot:
    """Load a base MarketSnapshot from LRU+TTL cache or live/offline sources."""
    cached = None if force_refresh else _MARKET_CACHE.get(norm)
    if cached is not None:
        return cached
    if allow_live:
        try:
            snap = _fetch_live_snapshot(norm)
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
            snap = _build_fallback_snapshot(norm)
    else:
        snap = _build_fallback_snapshot(norm)
    _MARKET_CACHE.set(norm, snap)
    return snap


def get_market_snapshot(
    ticker: str, force_refresh: bool = False, allow_live: bool = True
) -> MarketSnapshot:
    """Return a cached or freshly fetched MarketSnapshot plus any injected feed chunks."""
    norm = normalize_ticker(ticker)
    base = _load_base_snapshot(norm, force_refresh, allow_live)
    return MarketSnapshot(
        ticker=base.ticker,
        company_name=base.company_name,
        sector=base.sector,
        current_price=base.current_price,
        return_1m_pct=base.return_1m_pct,
        return_3m_pct=base.return_3m_pct,
        realized_vol_pct=base.realized_vol_pct,
        trailing_pe=base.trailing_pe,
        market_cap_inr_cr=base.market_cap_inr_cr,
        chunks=list(base.chunks) + get_injected_chunks(norm),
        data_mode=base.data_mode,
        fetched_at=base.fetched_at,
    )


def list_companies(allow_live: bool = True) -> list[CompanySummary]:
    """Return summary metadata for all 5 supported NSE tickers."""
    return [
        CompanySummary(
            ticker=s.ticker,
            company_name=s.company_name,
            sector=s.sector,
            current_price=s.current_price,
            return_1m_pct=s.return_1m_pct,
            return_3m_pct=s.return_3m_pct,
            realized_vol_pct=s.realized_vol_pct,
            trailing_pe=s.trailing_pe,
            market_cap_inr_cr=s.market_cap_inr_cr,
            data_mode=s.data_mode,
            chunks_count=len(s.chunks),
        )
        for s in (get_market_snapshot(t, allow_live=allow_live) for t in SUPPORTED_TICKERS)
    ]
