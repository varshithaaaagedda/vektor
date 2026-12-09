"""Live NSE market data & public business RSS ingestion for Vektor.

Fetches quotes, 3-month history, realized volatility, fundamentals, and news
via yfinance for the 5 supported NSE (.NS) tickers, supplements with public
business RSS feeds via feedparser + httpx, caches results with a 60-second TTL,
and provides deterministic offline fallback data when live requests fail.
"""

from __future__ import annotations

import html
import logging
import math
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import quote_plus

import httpx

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
except (ImportError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - serverless resilience
    yf = None  # type: ignore[assignment]
    YFINANCE_IMPORT_ERROR = str(exc)
    logger.warning("yfinance unavailable: %s", exc)

CACHE_TTL_SECONDS = 60  # 60-second thread-safe TTL cache
TICKER_PATTERN = re.compile(r"^[A-Z0-9]{1,15}\.NS$")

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
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Mint Markets", "https://www.livemint.com/rss/markets"),
]


@dataclass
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


_CACHE_LOCK = threading.RLock()
_MARKET_CACHE: dict[str, MarketSnapshot] = {}
_RSS_CACHE: dict[str, object] = {"fetched_at": 0.0, "entries": []}
_INJECTED_FEED_CHUNKS: dict[str, list[DocumentChunk]] = {}


def normalize_ticker(ticker: str) -> str:
    """Validate and normalize an NSE ticker symbol against ^[A-Z0-9]{1,15}\\.NS$ and allowlist."""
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
    """Clear market, RSS, and injected feed caches (primarily for testing)."""
    with _CACHE_LOCK:
        _MARKET_CACHE.clear()
        _RSS_CACHE["fetched_at"] = 0.0
        _RSS_CACHE["entries"] = []
        _INJECTED_FEED_CHUNKS.clear()


def append_injected_chunk(ticker: str, chunk: DocumentChunk) -> None:
    """Append a live injected DocumentChunk to a ticker's feed."""
    norm = normalize_ticker(ticker)
    with _CACHE_LOCK:
        _INJECTED_FEED_CHUNKS.setdefault(norm, []).append(chunk)


def get_injected_chunks(ticker: str) -> list[DocumentChunk]:
    """Return all injected chunks currently attached to a ticker."""
    norm = normalize_ticker(ticker)
    with _CACHE_LOCK:
        return list(_INJECTED_FEED_CHUNKS.get(norm, []))


def _fetch_public_rss_entries(timeout_sec: float = 3.0) -> list[dict[str, str]]:
    """Fetch public Indian business RSS items with a thread-safe 60-second TTL cache."""
    now = time.time()
    with _CACHE_LOCK:
        cached_at = float(_RSS_CACHE.get("fetched_at", 0.0))
        if now - cached_at < CACHE_TTL_SECONDS and _RSS_CACHE.get("entries"):
            return list(_RSS_CACHE["entries"])  # type: ignore[arg-type]

    if feedparser is None:
        return []
    entries: list[dict[str, str]] = []
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=True) as client:
            for source_name, url in PUBLIC_BUSINESS_RSS_FEEDS:
                try:
                    resp = client.get(url, headers={"User-Agent": "VektorResearchBot/1.0"})
                    if resp.status_code != 200:
                        continue
                    parsed = feedparser.parse(resp.text)
                    for item in parsed.entries[:15]:
                        title = html.unescape(re.sub(r"<[^>]+>", " ", str(item.get("title", "")))).strip()
                        raw_summary = str(item.get("summary", item.get("description", "")))
                        summary = html.unescape(re.sub(r"<[^>]+>", " ", raw_summary))
                        summary = re.sub(r"\s+", " ", summary).strip()
                        link = str(item.get("link", url)).strip() or url
                        pub = str(item.get("published", "")).strip()
                        if title:
                            entries.append(
                                {
                                    "source_name": source_name,
                                    "title": title,
                                    "summary": summary,
                                    "link": link,
                                    "published": pub,
                                }
                            )
                except (httpx.HTTPError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - network resilience
                    logger.debug("RSS fetch skipped for %s: %s", url, exc)
    except (httpx.HTTPError, ValueError, RuntimeError, OSError) as exc:  # pragma: no cover - network resilience
        logger.debug("RSS client error: %s", exc)

    if entries:
        with _CACHE_LOCK:
            _RSS_CACHE["fetched_at"] = now
            _RSS_CACHE["entries"] = entries
    return entries


def _build_fallback_snapshot(ticker: str) -> MarketSnapshot:
    """Create a deterministic offline MarketSnapshot with verifiable chunks."""
    meta = SUPPORTED_COMPANIES[ticker]
    fb: dict[str, object] = meta["fallback"]  # type: ignore[assignment]
    company_name = str(meta["company_name"])
    sector = str(meta["sector"])
    now_iso = datetime.now(UTC).isoformat()
    slug = ticker.replace(".NS", "").lower()

    price = float(fb["current_price"])
    ret_1m = float(fb["return_1m_pct"])
    ret_3m = float(fb["return_3m_pct"])
    vol = float(fb["realized_vol_pct"])
    pe = float(fb["trailing_pe"])
    mcap = float(fb["market_cap_inr_cr"])
    high_52 = float(fb["fifty_two_week_high"])
    low_52 = float(fb["fifty_two_week_low"])
    roe = float(fb["roe_pct"])
    rev_g = float(fb["revenue_growth_pct"])

    chunks: list[DocumentChunk] = [
        DocumentChunk(
            chunk_id=f"{slug}-mkt-1",
            ticker=ticker,
            source_name="Yahoo Finance NSE Market Data (Cached Fallback)",
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}",
            trust_tier=1,
            title=f"{ticker} 3M Price & Volatility Summary",
            content=(
                f"{company_name} ({ticker}) closed at INR {price:.2f} in the {sector} sector. "
                f"1-month return is {ret_1m:+.2f}%, 3-month return is {ret_3m:+.2f}%, and "
                f"annualized 3-month realized volatility is {vol:.2f}%. "
                f"52-week range is INR {low_52:.2f} to INR {high_52:.2f}."
            ),
            published_at=now_iso,
        ),
        DocumentChunk(
            chunk_id=f"{slug}-fund-1",
            ticker=ticker,
            source_name="Yahoo Finance Fundamentals (Cached Fallback)",
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/key-statistics",
            trust_tier=1,
            title=f"{ticker} Valuation & Fundamentals",
            content=(
                f"{company_name} trades at a trailing P/E of {pe:.2f}x with a market capitalization "
                f"of INR {mcap:,.0f} crore. Return on equity stands at {roe:.2f}% with "
                f"year-over-year revenue growth of {rev_g:.2f}%."
            ),
            published_at=now_iso,
        ),
    ]

    news_items = fb.get("news", [])
    for idx, item in enumerate(news_items, start=1):  # type: ignore[arg-type]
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
        current_price=price,
        return_1m_pct=ret_1m,
        return_3m_pct=ret_3m,
        realized_vol_pct=vol,
        trailing_pe=pe,
        market_cap_inr_cr=mcap,
        chunks=chunks,
        data_mode="fallback",
    )


def _extract_yfinance_news_chunks(ticker: str, raw_news: list, slug: str) -> list[DocumentChunk]:
    """Normalize yfinance 1.x nested news dictionaries into Tier-2 DocumentChunks."""
    chunks: list[DocumentChunk] = []
    for idx, item in enumerate(raw_news[:4], start=1):
        if not isinstance(item, dict):
            continue
        content_obj = item.get("content") if isinstance(item.get("content"), dict) else item
        title = str(content_obj.get("title", "")).strip()
        summary = str(content_obj.get("summary") or content_obj.get("description") or "").strip()
        if not title and not summary:
            continue

        provider = content_obj.get("provider")
        if isinstance(provider, dict):
            source_name = str(provider.get("displayName", "Yahoo Finance News")).strip()
        else:
            source_name = str(content_obj.get("publisher", "Yahoo Finance News")).strip()

        canon = content_obj.get("canonicalUrl")
        click = content_obj.get("clickThroughUrl")
        if isinstance(canon, dict) and canon.get("url"):
            source_url = str(canon["url"])
        elif isinstance(click, dict) and click.get("url"):
            source_url = str(click["url"])
        else:
            source_url = str(
                content_obj.get("link") or f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/news"
            )

        pub_date = str(content_obj.get("pubDate") or content_obj.get("displayTime") or "")
        body = f"{title}. {summary}".strip() if summary else title
        chunks.append(
            DocumentChunk(
                chunk_id=f"{slug}-yfnews-{idx}",
                ticker=ticker,
                source_name=source_name or "Yahoo Finance News",
                source_url=source_url,
                trust_tier=2,
                title=title,
                content=body,
                published_at=pub_date,
            )
        )
    return chunks


def _fetch_live_snapshot(ticker: str) -> MarketSnapshot:
    """Fetch live market quote, 3M history, fundamentals, and news via yfinance + RSS."""
    meta = SUPPORTED_COMPANIES[ticker]
    company_name = str(meta["company_name"])
    default_sector = str(meta["sector"])
    slug = ticker.replace(".NS", "").lower()
    now_iso = datetime.now(UTC).isoformat()

    if yf is None:
        raise RuntimeError(f"yfinance unavailable: {YFINANCE_IMPORT_ERROR}")
    yf_ticker = yf.Ticker(ticker)
    hist = yf_ticker.history(period="3mo")
    if hist is None or hist.empty or len(hist) < 22:
        raise RuntimeError(f"Insufficient 3M price history returned by yfinance for {ticker}")

    closes = hist["Close"].dropna()
    current_price = float(closes.iloc[-1])
    price_1m_ago = float(closes.iloc[-22]) if len(closes) >= 22 else float(closes.iloc[0])
    price_3m_ago = float(closes.iloc[0])

    ret_1m_pct = ((current_price / price_1m_ago) - 1.0) * 100.0
    ret_3m_pct = ((current_price / price_3m_ago) - 1.0) * 100.0

    daily_returns = closes.pct_change().dropna()
    realized_vol_pct = float(daily_returns.std() * math.sqrt(252) * 100.0) if len(daily_returns) > 1 else 20.0

    info: dict[str, object] = {}
    try:
        info = yf_ticker.info or {}
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, httpx.HTTPError) as exc:
        logger.debug("yfinance info fallback for %s: %s", ticker, exc)
        info = {}

    sector = str(info.get("sector") or default_sector)
    long_name = str(info.get("longName") or info.get("shortName") or company_name)
    trailing_pe = float(info.get("trailingPE") or meta["fallback"]["trailing_pe"])  # type: ignore[index]
    raw_mcap = info.get("marketCap")
    market_cap_inr_cr = (
        float(raw_mcap) / 1e7 if raw_mcap else float(meta["fallback"]["market_cap_inr_cr"])  # type: ignore[index]
    )
    high_52 = float(info.get("fiftyTwoWeekHigh") or closes.max())
    low_52 = float(info.get("fiftyTwoWeekLow") or closes.min())
    roe_raw = info.get("returnOnEquity")
    roe_pct = float(roe_raw) * 100.0 if isinstance(roe_raw, (int, float)) else float(meta["fallback"]["roe_pct"])  # type: ignore[index]
    rev_raw = info.get("revenueGrowth")
    rev_pct = float(rev_raw) * 100.0 if isinstance(rev_raw, (int, float)) else float(meta["fallback"]["revenue_growth_pct"])  # type: ignore[index]

    chunks: list[DocumentChunk] = [
        DocumentChunk(
            chunk_id=f"{slug}-mkt-1",
            ticker=ticker,
            source_name="Yahoo Finance NSE Market Data",
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}",
            trust_tier=1,
            title=f"{ticker} Live NSE 3M Price & Volatility",
            content=(
                f"{long_name} ({ticker}) last traded at INR {current_price:.2f} in the {sector} sector. "
                f"1-month return is {ret_1m_pct:+.2f}%, 3-month return is {ret_3m_pct:+.2f}%, and "
                f"annualized 3-month realized volatility is {realized_vol_pct:.2f}%. "
                f"52-week range is INR {low_52:.2f} to INR {high_52:.2f}."
            ),
            published_at=now_iso,
        ),
        DocumentChunk(
            chunk_id=f"{slug}-fund-1",
            ticker=ticker,
            source_name="Yahoo Finance Fundamentals",
            source_url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/key-statistics",
            trust_tier=1,
            title=f"{ticker} Key Valuation & Financial Ratios",
            content=(
                f"{long_name} ({ticker}) trades at a trailing P/E of {trailing_pe:.2f}x with a "
                f"market capitalization of INR {market_cap_inr_cr:,.0f} crore. Return on equity is "
                f"{roe_pct:.2f}% and revenue growth is {rev_pct:+.2f}%."
            ),
            published_at=now_iso,
        ),
    ]

    try:
        yf_news = getattr(yf_ticker, "news", []) or []
        chunks.extend(_extract_yfinance_news_chunks(ticker, yf_news, slug))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:
        logger.debug("yfinance news skipped for %s: %s", ticker, exc)

    keywords = [str(k).lower() for k in meta["keywords"]]  # type: ignore[attr-defined]
    rss_entries = _fetch_public_rss_entries()
    rss_added = 0
    for item in rss_entries:
        haystack = f"{item['title']} {item['summary']}".lower()
        if any(kw in haystack for kw in keywords):
            rss_added += 1
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{slug}-rss-{rss_added}",
                    ticker=ticker,
                    source_name=item["source_name"],
                    source_url=item["link"],
                    trust_tier=2,
                    title=item["title"],
                    content=f"{item['title']}. {item['summary']}".strip(),
                    published_at=item["published"],
                )
            )
            if rss_added >= 3:
                break

    # Guarantee at least two Tier-2 news chunks if external news APIs returned empty
    if not any(c.trust_tier == 2 for c in chunks):
        fb_snapshot = _build_fallback_snapshot(ticker)
        chunks.extend([c for c in fb_snapshot.chunks if c.trust_tier == 2])

    return MarketSnapshot(
        ticker=ticker,
        company_name=long_name,
        sector=sector,
        current_price=round(current_price, 2),
        return_1m_pct=round(ret_1m_pct, 2),
        return_3m_pct=round(ret_3m_pct, 2),
        realized_vol_pct=round(realized_vol_pct, 2),
        trailing_pe=round(trailing_pe, 2),
        market_cap_inr_cr=round(market_cap_inr_cr, 2),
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
    now = time.time()
    with _CACHE_LOCK:
        cached = _MARKET_CACHE.get(norm)
        if cached is not None and not force_refresh and (now - cached.fetched_at) < CACHE_TTL_SECONDS:
            base_snapshot = cached
        else:
            base_snapshot = None  # type: ignore[assignment]

    if base_snapshot is None:
        if allow_live:
            try:
                base_snapshot = _fetch_live_snapshot(norm)
            except (ImportError, ValueError, RuntimeError, OSError, KeyError, TypeError, httpx.HTTPError) as exc:
                logger.warning("Falling back to offline market data for %s: %s", norm, exc)
                base_snapshot = _build_fallback_snapshot(norm)
        else:
            base_snapshot = _build_fallback_snapshot(norm)
        with _CACHE_LOCK:
            _MARKET_CACHE[norm] = base_snapshot

    injected = get_injected_chunks(norm)
    combined_chunks = list(base_snapshot.chunks) + injected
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
