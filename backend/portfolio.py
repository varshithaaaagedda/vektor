"""Volatility-targeted educational paper portfolio engine for Vektor.

Enforces hard institutional risk caps across the 5 NSE tickers:
- Max 12% single-stock weight
- Max 25% sector weight
- Min 15% cash buffer (max 85% invested)
Computes Sharpe estimate, max drawdown estimate, and -10% market stress test.
"""

from __future__ import annotations

import logging
import math
import threading
from collections import deque
from datetime import UTC, datetime

from backend.schemas import (
    PortfolioAuditEntry,
    PortfolioPosition,
    PortfolioState,
    ResearchReport,
)

logger = logging.getLogger(__name__)

MAX_STOCK_WEIGHT = 0.12
MAX_SECTOR_WEIGHT = 0.25
MIN_CASH_BUFFER = 0.15
MAX_INVESTED_WEIGHT = 1.0 - MIN_CASH_BUFFER
TARGET_PORTFOLIO_VOL = 0.12
RISK_FREE_RATE_INR = 0.065
DEFAULT_CAPITAL_INR = 1_000_000.0
ASSUMED_PAIR_CORR = 0.35
MIN_VOL_FLOOR = 0.10
MAX_AUDIT_ENTRIES = 64
PROJECTION_ITERATIONS = 10

PAPER_ONLY_NOTICE = (
    "Educational Paper Portfolio Simulation Only — no live brokerage execution, "
    "no guaranteed returns, and not SEBI-registered investment advice."
)

BEGINNER_JARGON_DEFINITIONS: dict[str, dict[str, str]] = {
    "Sharpe": {
        "en": "Sharpe Ratio measures how much return a portfolio earns per unit of volatility risk above a safe T-bill rate. Higher means smoother risk-adjusted growth.",
        "hi": "शार्प अनुपात (Sharpe) बताता है कि सुरक्षित ब्याज दर से ऊपर प्रति इकाई जोखिम पर कितना अतिरिक्त रिटर्न मिल रहा है।",
        "ml": "സുരക്ഷിത പലിശനിരക്കിന് മുകളിലായി ഓരോ യൂണിറ്റ് റിസ്കിനും ലഭിക്കുന്ന അധിക വരുമാനമാണ് ഷാർപ്പ് അനുപാതം (Sharpe).",
        "ta": "ஷார்ப் விகிதம் (Sharpe) என்பது பாதுகாப்பான வட்டியை விட ஒவ்வொரு அலகு அபாயத்திற்கும் கிடைக்கும் கூடுதல் வருமானத்தை அளவிடுகிறது.",
    },
    "Max Drawdown": {
        "en": "Max Drawdown is the largest peak-to-trough drop a portfolio could experience during a downturn before recovering.",
        "hi": "मैक्स ड्रॉडाउन (Max Drawdown) वह सबसे बड़ी गिरावट है जो किसी पोर्टफोलियो में शिखर से निचले स्तर तक आ सकती है।",
        "ml": "മാക്സ് ഡ്രോഡൗൺ (Max Drawdown) എന്നത് ഒരു പോർട്ട്ഫോളിയോയ്ക്ക് ഉയർന്ന നിലയിൽ നിന്ന് താഴ്ചയിലേക്കുണ്ടാകാവുന്ന ഏറ്റവും വലിയ ഇടിവാണ്.",
        "ta": "மேக்ஸ் டிராடவுன் (Max Drawdown) என்பது ஒரு போர்ட்ஃபோலியோ உச்சத்தில் இருந்து கீழே சந்திக்கக்கூடிய மிகப்பெரிய வீழ்ச்சியாகும்.",
    },
    "Position Cap": {
        "en": "Position Cap limits how much money goes into a single stock (12% max) or sector (25% max) so one bad headline cannot sink your portfolio.",
        "hi": "पोजीशन कैप (Position Cap) किसी एक शेयर (अधिकतम 12%) या सेक्टर (अधिकतम 25%) में निवेश की सीमा तय करता है ताकि एक झटके से पूरा पोर्टफोलियो प्रभावित न हो।",
        "ml": "പൊസിഷൻ ക്യാപ് (Position Cap) ഒരു ഓഹരിയിൽ (പരമാവധി 12%) അല്ലെങ്കിൽ മേഖലയിൽ (പരമാവധി 25%) നിക്ഷേപിക്കാവുന്ന പരിധി നിശ്ചയിക്കുന്നു.",
        "ta": "பொசிஷன் கேப் (Position Cap) என்பது ஒரு பங்கில் (அதிகபட்சம் 12%) அல்லது துறையில் (அதிகபட்சம் 25%) முதலீட்டு வரம்பை நிர்ணயிக்கிறது.",
    },
}

_AUDIT_LOCK = threading.RLock()
_AUDIT_LOG: deque[PortfolioAuditEntry] = deque(maxlen=MAX_AUDIT_ENTRIES)


def get_audit_log() -> list[PortfolioAuditEntry]:
    """Return recorded 2FA-verified paper rebalance audit entries."""
    with _AUDIT_LOCK:
        return list(_AUDIT_LOG)


def record_rebalance_audit(action: str, otp: str, note: str = "") -> PortfolioAuditEntry:
    """Append a bounded 2FA-verified paper rebalance audit entry."""
    entry = PortfolioAuditEntry(
        timestamp=datetime.now(UTC).isoformat(),
        action=action,
        verified_2fa=True,
        otp_last2=otp[-2:] if len(otp) >= 2 else "",
        note=note or "Paper portfolio rebalance verified via 2FA.",
    )
    with _AUDIT_LOCK:
        _AUDIT_LOG.append(entry)
    logger.info("Recorded 2FA-verified paper portfolio audit entry: %s", action)
    return entry


def _scale_sector_caps(
    weights: dict[str, float],
    sectors: dict[str, str],
    max_sector: float,
) -> None:
    """Scale down weights in any sector exceeding max_sector in place."""
    sector_totals: dict[str, float] = {}
    for ticker, weight in weights.items():
        sec = sectors[ticker]
        sector_totals[sec] = sector_totals.get(sec, 0.0) + weight
    for sec, total in sector_totals.items():
        if total > max_sector > 0.0:
            scale = max_sector / total
            for ticker in list(weights):
                if sectors[ticker] == sec:
                    weights[ticker] *= scale


def enforce_risk_caps(
    raw_weights: dict[str, float],
    sectors: dict[str, str],
    max_stock: float = MAX_STOCK_WEIGHT,
    max_sector: float = MAX_SECTOR_WEIGHT,
    max_total: float = MAX_INVESTED_WEIGHT,
) -> dict[str, float]:
    """Project raw weights onto the 12% stock / 25% sector / 15% cash capped simplex."""
    weights = {t: max(0.0, float(w)) for t, w in raw_weights.items()}
    for _ in range(PROJECTION_ITERATIONS):
        for ticker, weight in list(weights.items()):
            if weight > max_stock:
                weights[ticker] = max_stock
        _scale_sector_caps(weights, sectors, max_sector)
        total = sum(weights.values())
        if total > max_total > 0.0:
            scale = max_total / total
            weights = {t: w * scale for t, w in weights.items()}
    return {t: math.floor(w * 10000.0) / 10000.0 for t, w in weights.items()}


def _compute_initial_weights(reports: list[ResearchReport]) -> dict[str, float]:
    """Compute inverse-volatility conviction weights prior to cap projection."""
    raw_scores = {
        r.ticker: (max(0.05, r.calibrated_prob - 0.25) / max(r.realized_vol_pct / 100.0, 0.12))
        * TARGET_PORTFOLIO_VOL
        for r in reports
    }
    total_raw = sum(raw_scores.values())
    if total_raw <= 0.0:
        return {r.ticker: 0.10 for r in reports}
    scale = min(MAX_INVESTED_WEIGHT, total_raw) / total_raw
    weights = {t: score * scale for t, score in raw_scores.items()}
    current_sum = sum(weights.values())
    if 0.0 < current_sum < 0.50:
        boost = MAX_INVESTED_WEIGHT / current_sum
        weights = {t: w * boost for t, w in weights.items()}
    return weights


def _build_position(report: ResearchReport, weight: float, capital_inr: float) -> PortfolioPosition:
    """Create a PortfolioPosition record from a ResearchReport and capped weight."""
    allocated_inr = round(capital_inr * weight, 2)
    shares = int(allocated_inr // report.current_price) if report.current_price > 0 else 0
    pct_weight = round(weight * 100.0, 2)
    return PortfolioPosition(
        ticker=report.ticker,
        company_name=report.company_name,
        sector=report.sector,
        price=report.current_price,
        realized_vol=report.realized_vol_pct,
        calibrated_prob=report.calibrated_prob,
        target_weight=pct_weight,
        allocated_inr=allocated_inr,
        shares=shares,
        rationale=(
            f"Vol-targeted weight ({pct_weight}%) within 12% stock / 25% sector caps; "
            f"{report.dissent_label}, {report.verdict}."
        ),
    )


def _pair_covariance(reports: list[ResearchReport], weights: dict[str, float]) -> float:
    """Compute assumed pairwise covariance contribution across holdings."""
    total = 0.0
    for i, r_i in enumerate(reports):
        vi = max(r_i.realized_vol_pct / 100.0, MIN_VOL_FLOOR)
        for r_j in reports[i + 1 :]:
            vj = max(r_j.realized_vol_pct / 100.0, MIN_VOL_FLOOR)
            total += 2.0 * ASSUMED_PAIR_CORR * weights[r_i.ticker] * weights[r_j.ticker] * vi * vj
    return total


def _compute_portfolio_risk(
    reports: list[ResearchReport],
    capped_weights: dict[str, float],
) -> tuple[float, float]:
    """Return (sharpe_estimate, max_drawdown_pct) from position weights and covariance."""
    weighted_exp = sum(
        capped_weights[r.ticker] * (RISK_FREE_RATE_INR + (r.calibrated_prob - 0.50) * 0.25)
        for r in reports
    )
    weighted_var = sum(
        (capped_weights[r.ticker] * max(r.realized_vol_pct / 100.0, MIN_VOL_FLOOR)) ** 2
        for r in reports
    )
    port_vol = math.sqrt(max(1e-6, weighted_var + _pair_covariance(reports, capped_weights)))
    invested_weight = sum(capped_weights.values())
    total_exp = weighted_exp + (1.0 - invested_weight) * RISK_FREE_RATE_INR
    sharpe = round((total_exp - RISK_FREE_RATE_INR) / port_vol, 2) if port_vol > 0 else 0.0
    return sharpe, round(min(45.0, port_vol * 1.65 * 100.0), 2)


def _aggregate_sector_weights(positions: list[PortfolioPosition]) -> dict[str, float]:
    """Sum target position weights by sector."""
    totals: dict[str, float] = {}
    for pos in positions:
        totals[pos.sector] = round(totals.get(pos.sector, 0.0) + pos.target_weight, 2)
    return totals


def _cap_and_notice_fields() -> dict[str, object]:
    """Return static cap metadata, notice, and beginner jargon fields for PortfolioState."""
    return {
        "max_single_stock_cap_pct": round(MAX_STOCK_WEIGHT * 100.0, 1),
        "max_sector_cap_pct": round(MAX_SECTOR_WEIGHT * 100.0, 1),
        "min_cash_buffer_pct": round(MIN_CASH_BUFFER * 100.0, 1),
        "paper_only_notice": PAPER_ONLY_NOTICE,
        "jargon_definitions": {t: langs["en"] for t, langs in BEGINNER_JARGON_DEFINITIONS.items()},
    }


def _assemble_portfolio_state(
    positions: list[PortfolioPosition],
    capital_inr: float,
    invested_w: float,
    sharpe: float,
    max_dd: float,
) -> PortfolioState:
    """Assemble PortfolioState with institutional cap metadata and stress tests."""
    invested_pct = round(invested_w * 100.0, 2)
    cash_pct = round(100.0 - invested_pct, 2)
    return PortfolioState(
        capital_inr=round(capital_inr, 2),
        cash_buffer_pct=cash_pct,
        cash_inr=round(capital_inr * (cash_pct / 100.0), 2),
        invested_pct=invested_pct,
        positions=positions,
        sector_weights=_aggregate_sector_weights(positions),
        sharpe_estimate=sharpe,
        max_drawdown_pct=max_dd,
        stress_test_minus_10pct_inr=round(-capital_inr * invested_w * 0.10, 2),
        stress_test_minus_10pct_portfolio_pct=round(-invested_w * 10.0, 2),
        audit_log=get_audit_log(),
        generated_at=datetime.now(UTC).isoformat(),
        **_cap_and_notice_fields(),  # type: ignore[arg-type]
    )


def build_portfolio(
    reports: list[ResearchReport],
    capital_inr: float = DEFAULT_CAPITAL_INR,
) -> PortfolioState:
    """Construct a volatility-targeted, cap-constrained paper portfolio from ResearchReports."""
    if not reports:
        raise ValueError("At least one ResearchReport is required to build a portfolio.")
    sectors = {r.ticker: r.sector for r in reports}
    capped = enforce_risk_caps(_compute_initial_weights(reports), sectors)
    positions = [_build_position(r, capped[r.ticker], capital_inr) for r in reports]
    sharpe, max_dd = _compute_portfolio_risk(reports, capped)
    return _assemble_portfolio_state(positions, capital_inr, sum(capped.values()), sharpe, max_dd)
