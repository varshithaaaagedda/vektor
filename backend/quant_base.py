"""Deterministic quantitative base probability model for Vektor.

Produces a conservative base probability strictly bounded in [0.35, 0.65]
from live 1-month and 3-month price momentum and annualized realized volatility.
"""

from __future__ import annotations

import math

MIN_BASE_PROB = 0.35
MAX_BASE_PROB = 0.65


def compute_quant_base(
    return_1m_pct: float,
    return_3m_pct: float,
    realized_vol_pct: float,
) -> float:
    """Compute deterministic base probability in [0.35, 0.65] from momentum & volatility.

    - Positive 1M (60% weight) and 3M (40% weight) momentum nudges probability above 0.50.
    - Elevated annualized volatility above a 20% baseline dampens conviction toward 0.50
      and applies a mild risk penalty.
    """
    blended_momentum_pct = 0.60 * return_1m_pct + 0.40 * return_3m_pct
    vol_floor = max(realized_vol_pct, 10.0)
    risk_adjusted_momentum = blended_momentum_pct / (vol_floor / 20.0)

    # Smooth bounded score via tanh mapped into [0.35, 0.65]
    raw_signal = math.tanh(risk_adjusted_momentum / 14.0)
    vol_penalty = max(0.0, (realized_vol_pct - 25.0) * 0.0015)
    prob = 0.50 + 0.15 * raw_signal - vol_penalty
    clamped = max(MIN_BASE_PROB, min(MAX_BASE_PROB, prob))
    return round(clamped, 4)
