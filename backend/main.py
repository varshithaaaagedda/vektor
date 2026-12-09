"""FastAPI HTTP routing layer for Vektor — Zero-Trust AI Equity Research Desk."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["HOME"] = "/tmp"
os.environ["XDG_CACHE_HOME"] = "/tmp"
os.environ["YF_CACHE_DIR"] = "/tmp"

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import secrets
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from backend import portfolio, schemas, services
from backend.agents import GENAI_IMPORT_ERROR, RISK_DISCLOSURE, genai, run_research_pipeline
from backend.cache import CACHE_TTL_SECONDS, MAX_CACHE_ENTRIES, LRUTTLCache
from backend.market_data import (
    SUPPORTED_TICKERS,
    YFINANCE_IMPORT_ERROR,
    append_injected_chunk,
    get_market_snapshot,
    list_companies,
    yf,
)

app = FastAPI(
    title="Vektor — Zero-Trust AI Equity Research Desk",
    version="1.0.0",
    description="Zero-trust multi-agent AI equity research desk (educational & paper portfolio only).",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_REPORT_CACHE: LRUTTLCache[str, schemas.ResearchReport] = LRUTTLCache(
    MAX_CACHE_ENTRIES, CACHE_TTL_SECONDS
)
_VERIFIED_2FA_TOKENS: LRUTTLCache[str, str] = LRUTTLCache(MAX_CACHE_ENTRIES, 3600)
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"


@app.middleware("http")
async def add_security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Attach baseline HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=()"
    return response


def _resolve_static(filename: str, media_type: str) -> FileResponse:
    """Return a FileResponse from frontend/ or public/, raising 404 if missing."""
    candidate = FRONTEND_DIR / filename
    target = candidate if candidate.is_file() else (PUBLIC_DIR / filename)
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"{filename} not found.")
    return FileResponse(target, media_type=media_type)


def _get_or_build_report(ticker: str, refresh: bool = False) -> schemas.ResearchReport:
    """Return a cached ResearchReport within the 60s LRU+TTL cache or run the pipeline."""
    norm = services.validate_ticker_or_400(ticker)
    cached = None if refresh else _REPORT_CACHE.get(norm)
    if cached is not None:
        return cached
    report = run_research_pipeline(get_market_snapshot(norm, force_refresh=refresh))
    _REPORT_CACHE.set(norm, report)
    return report


@app.get("/", include_in_schema=False)
def serve_frontend() -> FileResponse:
    """Serve the single-page Vektor HTML shell."""
    return _resolve_static("index.html", "text/html")


@app.get("/styles.css", include_in_schema=False)
def serve_styles() -> FileResponse:
    """Serve the Vektor stylesheet."""
    return _resolve_static("styles.css", "text/css")


@app.get("/app.js", include_in_schema=False)
def serve_script() -> FileResponse:
    """Serve the modular ES6+ frontend script."""
    return _resolve_static("app.js", "application/javascript")


@app.get("/api/health", response_model=schemas.HealthResponse)
def health_check() -> schemas.HealthResponse:
    """Service liveness and dependency status endpoint."""
    has_ui = (FRONTEND_DIR / "index.html").is_file() or (PUBLIC_DIR / "index.html").is_file()
    return schemas.HealthResponse(
        status="ok",
        service="Vektor — Zero-Trust AI Equity Research Desk",
        frontend_exists=has_ui,
        yfinance_loaded=yf is not None,
        genai_loaded=genai is not None,
        yfinance_error=YFINANCE_IMPORT_ERROR,
        genai_error=GENAI_IMPORT_ERROR,
    )


@app.get("/api/companies", response_model=schemas.CompaniesResponse)
def api_companies() -> schemas.CompaniesResponse:
    """List supported NSE tickers with live/cached market metadata."""
    return schemas.CompaniesResponse(companies=list_companies())


@app.get("/api/research/{ticker}", response_model=schemas.ResearchReport)
def api_research(ticker: str, refresh: bool = False) -> schemas.ResearchReport:
    """Return audited multi-agent ResearchReport for a supported NSE ticker."""
    return _get_or_build_report(ticker, refresh=refresh)


@app.post("/api/feed/inject", response_model=schemas.FeedInjectResponse)
def api_feed_inject(req: schemas.FeedInjectRequest) -> schemas.FeedInjectResponse:
    """Inject a preset or custom feed item into a ticker's live feed and re-run analysis."""
    norm = services.validate_ticker_or_400(req.ticker)
    before = _get_or_build_report(norm, refresh=False)
    chunk, preset_used = services.build_injected_chunk(norm, req)
    append_injected_chunk(norm, chunk)
    after = run_research_pipeline(get_market_snapshot(norm, force_refresh=False))
    _REPORT_CACHE.set(norm, after)
    return schemas.FeedInjectResponse(
        **services.execute_feed_injection(req, before, after, chunk, preset_used)
    )


@app.get("/api/portfolio", response_model=schemas.PortfolioState)
def api_portfolio(capital_inr: float = portfolio.DEFAULT_CAPITAL_INR) -> schemas.PortfolioState:
    """Return volatility-targeted, risk-capped paper portfolio across the 5 NSE tickers."""
    if capital_inr <= 0:
        raise HTTPException(status_code=400, detail="capital_inr must be greater than zero.")
    return portfolio.build_portfolio(
        [_get_or_build_report(t) for t in SUPPORTED_TICKERS], capital_inr
    )


@app.post("/api/verify-2fa", response_model=schemas.Verify2FAResponse)
def api_verify_2fa(req: schemas.Verify2FARequest) -> schemas.Verify2FAResponse:
    """Verify a 6-digit OTP (or demo OTP 482910) for paper rebalance authorization."""
    otp = req.otp.strip()
    if otp != services.DEMO_2FA_OTP and not services.OTP_PATTERN.match(otp):
        raise HTTPException(status_code=401, detail="Invalid OTP. Provide 6 digits or demo 482910.")
    token = secrets.token_hex(16)
    _VERIFIED_2FA_TOKENS.set(token, otp)
    return schemas.Verify2FAResponse(verified=True, session_token=token, message="2FA verified.")


@app.post("/api/portfolio/rebalance", response_model=schemas.PortfolioState)
def api_portfolio_rebalance(req: schemas.RebalanceRequest) -> schemas.PortfolioState:
    """Rebalance the paper portfolio after verifying 2FA OTP or session token."""
    return services.execute_rebalance(
        req.session_token,
        req.otp,
        req.capital_inr,
        req.note,
        _VERIFIED_2FA_TOKENS,
        _get_or_build_report,
    )


@app.get("/api/jargon", response_model=schemas.JargonResponse)
def api_jargon(lang: str = "en") -> schemas.JargonResponse:
    """Return beginner-friendly definitions for Sharpe, Max Drawdown, and Position Cap."""
    norm_lang = services.normalize_lang(lang)
    return schemas.JargonResponse(
        lang=norm_lang,
        definitions={
            t: langs[norm_lang] for t, langs in portfolio.BEGINNER_JARGON_DEFINITIONS.items()
        },
        all_languages=portfolio.BEGINNER_JARGON_DEFINITIONS,
        risk_disclosure=RISK_DISCLOSURE,
    )


@app.post("/api/ask", response_model=schemas.AskResponse)
def api_ask(req: schemas.AskRequest) -> schemas.AskResponse:
    """Answer an investor question strictly grounded in verified ticker citations."""
    return services.answer_investor_question(_get_or_build_report(req.ticker), req)


@app.post("/api/voice-command", response_model=schemas.VoiceCommandResponse)
def api_voice_command(req: schemas.VoiceCommandRequest) -> schemas.VoiceCommandResponse:
    """Interpret multilingual voice commands in en, hi, ml, or ta."""
    return services.handle_voice_command(req, _get_or_build_report)


@app.get("/api/export-tearsheet/{ticker}", response_class=PlainTextResponse)
def api_export_tearsheet(ticker: str) -> PlainTextResponse:
    """Export a formatted Markdown research tear-sheet for a supported NSE ticker."""
    report = _get_or_build_report(ticker)
    return PlainTextResponse(
        content=services.format_tearsheet_markdown(report),
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="vektor-{report.ticker}-tearsheet.md"'
        },
    )
