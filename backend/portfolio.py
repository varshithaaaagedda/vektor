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
from datetime import datetime, timezone
from typing import Dict, List

from backend.schemas import (
    PortfolioAuditEntry,
    PortfolioPosition,
    PortfolioState,
    ResearchReport,
)

logger = logging.getLogger(__name__)

MAX_SINGLE_STOCK_CAP = 0.12
MAX_SECTOR_CAP = 0.25
MIN_CASH_BUFFER = 0.15
MAX_INVESTED_WEIGHT = 1.0 - MIN_CASH_BUFFER  # 0.85
TARGET_PORTFOLIO_VOL = 0.12  # 12% annualized target volatility
RISK_FREE_RATE_INR = 0.065  # 6.5% Indian T-bill proxy

PAPER_ONLY_NOTICE = (
    "Educational Paper Portfolio Simulation Only — no live brokerage execution, "
    "no guaranteed returns, and not SEBI-registered investment advice."
)

BEGINNER_JARGON_DEFINITIONS: Dict[str, Dict[str, str]] = {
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
_AUDIT_LOG: List[PortfolioAuditEntry] = []


def get_audit_log() -> List[PortfolioAuditEntry]:
    """Return recorded 2FA-verified paper rebalance audit entries."""
    with _AUDIT_LOCK:
        return list(_AUDIT_LOG)


def record_rebalance_audit(action: str, otp: str, note: str = "") -> PortfolioAuditEntry:
    """Append a 2FA-verified paper rebalance audit entry."""
    entry = PortfolioAuditEntry(
        timestamp=datetime.now(timezone.utc).isoformat(),
        action=action,
        verified_2fa=True,
        otp_last2=otp[-2:] if len(otp) >= 2 else "",
        note=note or "Paper portfolio rebalance verified via 2FA.",
    )
    with _AUDIT_LOCK:
        _AUDIT_LOG.append(entry)
    logger.info("Recorded 2FA-verified paper portfolio audit entry: %s", action)
    return entry


def enforce_risk_caps(
    raw_weights: Dict[str, float],
    sectors: Dict[str, str],
    max_stock: float = MAX_SINGLE_STOCK_CAP,
    max_sector: float = MAX_SECTOR_CAP,
    max_total: float = MAX_INVESTED_WEIGHT,
) -> Dict[str, float]:
    """Project raw weights onto the feasible capped simplex.

    Guarantees:
    - 0 <= w_i <= max_stock (12%)
    - sum_{i in sector} w_i <= max_sector (25%)
    - sum_i w_i <= max_total (85%, leaving >= 15% cash buffer)
    """
    weights = {t: max(0.0, float(w)) for t, w in raw_weights.items()}

    for _ in range(10):
        # 1. Single-stock cap
        for t in list(weights.keys()):
            if weights[t] > max_stock:
                weights[t] = max_stock

        # 2. Sector cap
        sector_totals: Dict[str, float] = {}
        for t, w in weights.items():
            sec = sectors[t]
            sector_totals[sec] = sector_totals.get(sec, 0.0) + w

        for sec, sec_total in sector_totals.items():
            if sec_total > max_sector and sec_total > 0.0:
                scale = max_sector / sec_total
                for t in list(weights.keys()):
                    if sectors[t] == sec:
                        weights[t] *= scale

        # 3. Minimum cash buffer (total invested <= max_total)
        total = sum(weights.values())
        if total > max_total and total > 0.0:
            scale = max_total / total
            for t in list(weights.keys()):
                weights[t] *= scale

    # Floor to 4 decimal places so rounding never breaches caps
    floored = {t: math.floor(w * 10000.0) / 10000.0 for t, w in weights.items()}
    return floored


def build_portfolio(
    reports: List[ResearchReport],
    capital_inr: float = 1_000_000.0,
) -> PortfolioState:
    """Construct a volatility-targeted, cap-constrained paper portfolio from ResearchReports."""
    if not reports:
        raise ValueError("At least one ResearchReport is required to build a portfolio.")

    sectors: Dict[str, str] = {r.ticker: r.sector for r in reports}
    raw_scores: Dict[str, float] = {}
    for r in reports:
        vol_dec = max(r.realized_vol_pct / 100.0, 0.12)
        conviction = max(0.05, r.calibrated_prob - 0.25)
        # Inverse-volatility conviction score scaled toward target portfolio vol
        raw_scores[r.ticker] = (conviction / vol_dec) * TARGET_PORTFOLIO_VOL

    total_raw = sum(raw_scores.values())
    if total_raw > 0:
        # Target up to 85% invested before single-stock & sector caps
        scale = min(MAX_INVESTED_WEIGHT, sum(raw_scores.values())) / total_raw
        initial_weights = {t: raw_scores[t] * scale for t in raw_scores}
        # If raw_scores sum < 0.85, scale up toward target risk budget before capping
        if sum(initial_weights.values()) < 0.50:
            boost = MAX_INVESTED_WEIGHT / max(sum(initial_weights.values()), 1e-6)
            initial_weights = {t: w * boost for t, w in initial_weights.items()}
    else:
        initial_weights = {r.ticker: 0.10 for r in reports}

    capped_weights = enforce_risk_caps(initial_weights, sectors)

    positions: List[PortfolioPosition] = []
    sector_weights_pct: Dict[str, float] = {}
    weighted_expected_return = 0.0
    weighted_var = 0.0

    for r in reports:
        w = capped_weights[r.ticker]
        allocated_inr = round(capital_inr * w, 2)
        shares = int(allocated_inr // r.current_price) if r.current_price > 0 else 0
        vol_dec = max(r.realized_vol_pct / 100.0, 0.10)

        # Conservative expected annual return estimate anchored near risk-free + modest edge
        expected_ret = RISK_FREE_RATE_INR + (r.calibrated_prob - 0.50) * 0.25
        weighted_expected_return += w * expected_ret
        weighted_var += (w * vol_dec) ** 2

        sector_weights_pct[r.sector] = round(
            sector_weights_pct.get(r.sector, 0.0) + (w * 100.0), 2
        )

        positions.append(
            PortfolioPosition(
                ticker=r.ticker,
                company_name=r.company_name,
                sector=r.sector,
                price=r.current_price,
                realized_vol=r.realized_vol_pct,
                calibrated_prob=r.calibrated_prob,
                target_weight=round(w * 100.0, 2),
                allocated_inr=allocated_inr,
                shares=shares,
                rationale=(
                    f"Vol-targeted weight ({round(w * 100.0, 2)}%) within 12% stock / 25% sector caps; "
                    f"{r.dissent_label}, {r.verdict}."
                ),
            )
        )

    invested_weight = sum(capped_weights.values())
    invested_pct = round(invested_weight * 100.0, 2)
    cash_buffer_pct = round(100.0 - invested_pct, 2)
    cash_inr = round(capital_inr * (cash_buffer_pct / 100.0), 2)

    # Assume moderate average equity correlation rho=0.35 for diversified NSE large-caps
    pair_cov = 0.0
    for i, r_i in enumerate(reports):
        for j, r_j in enumerate(reports):
            if i < j:
                vi = max(r_i.realized_vol_pct / 100.0, 0.10)
                vj = max(r_j.realized_vol_pct / 100.0, 0.10)
                pair_cov += 2.0 * 0.35 * capped_weights[r_i.ticker] * capped_weights[r_j.ticker] * vi * vj

    port_vol = math.sqrt(max(1e-6, weighted_var + pair_cov))
    cash_return = (1.0 - invested_weight) * RISK_FREE_RATE_INR
    total_exp_ret = weighted_expected_return + cash_return
    sharpe_estimate = round((total_exp_ret - RISK_FREE_RATE_INR) / port_vol, 2) if port_vol > 0 else 0.0

    # Parametric 1-year 95% drawdown proxy
    max_drawdown_pct = round(min(45.0, port_vol * 1.65 * 100.0), 2)

    # -10% equity market stress test (cash buffer is insulated)
    stress_inr = round(-capital_inr * invested_weight * 0.10, 2)
    stress_pct = round(-invested_weight * 10.0, 2)

    return PortfolioState(
        capital_inr=round(capital_inr, 2),
        cash_buffer_pct=cash_buffer_pct,
        cash_inr=cash_inr,
        invested_pct=invested_pct,
        positions=positions,
        sector_weights=sector_weights_pct,
        max_single_stock_cap_pct=12.0,
        max_sector_cap_pct=25.0,
        min_cash_buffer_pct=15.0,
        sharpe_estimate=sharpe_estimate,
        max_drawdown_pct=max_drawdown_pct,
        stress_test_minus_10pct_inr=stress_inr,
        stress_test_minus_10pct_portfolio_pct=stress_pct,
        paper_only_notice=PAPER_ONLY_NOTICE,
        jargon_definitions={term: langs["en"] for term, langs in BEGINNER_JARGON_DEFINITIONS.items()},
        audit_log=get_audit_log(),
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
