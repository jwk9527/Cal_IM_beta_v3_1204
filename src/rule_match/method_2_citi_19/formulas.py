"""Pure Method_2_CITI_19 formulas. No I/O. No import of Method 1."""

from __future__ import annotations

import math

from rule_match.method_2_citi_19.config import (
    CONCENTRATION_SHOCK_RATE,
    LIQ_D_FULL,
    LIQ_D_ZERO,
    LIQ_MID_COEFF,
    POSITION_CONC_TRANCHES,
    SECTOR_ALL_BLANK_RATE,
    SECTOR_CONC_TRANCHES,
    SMALL_CAP_MULTIPLIER_BREAKS,
    SMALL_CAP_MULTIPLIER_TOP,
    VOL_RATE,
    VOL_THRESHOLD,
)


def tranche_t(x: float, a: float, b: float) -> float:
    """Official tranche function T(x; a, b) = [min(x, b) − a]_+."""
    return max(min(float(x), float(b)) - float(a), 0.0)


def scheduled_share(p: float, tranches: tuple[tuple[float, float, float], ...]) -> float:
    """Σ rate_k × T(p; a_k, b_k). This is a fraction of GMV, not of V_i."""
    return sum(rate * tranche_t(p, a, b) for a, b, rate in tranches)


def residual_scheduled_dollar(
    *,
    p: float,
    gmv: float,
    base_rate: float,
    tranches: tuple[tuple[float, float, float], ...],
) -> float:
    """Dollar add-on = (1 − base_rate) × G × Σ rate T(p; a, b).

    p is the full-book GMV share. The dollar figure is then scaled onto
    residual notional. If p = 0 or G = 0 the add-on is 0.
    """
    if gmv <= 0 or p <= 0:
        return 0.0
    scale = max(0.0, 1.0 - float(base_rate))
    return scale * float(gmv) * scheduled_share(p, tranches)


def market_shock(long_notional: float, short_notional: float, shock_rate: float, gains_factor: float) -> float:
    """Book-level worst-case drawdown (absolute amount).

    M = shock × max{ B − g S, S − g B } with B, S ≥ 0 the long / short notionals.
    A zero floor on leftover gains does not change the max when B, S ≥ 0.
    """
    b = max(0.0, float(long_notional))
    s = max(0.0, float(short_notional))
    up = b - float(gains_factor) * s
    down = s - float(gains_factor) * b
    return float(shock_rate) * max(up, down)


def minimum_margin(gmv: float, min_rate: float) -> float:
    return float(min_rate) * max(0.0, float(gmv))


def concentration_shock(max_v: float, rate: float = CONCENTRATION_SHOCK_RATE) -> float:
    return float(rate) * max(0.0, float(max_v))


def small_cap_multiplier(r: float | None) -> float:
    """m(r); endpoints step UP. r is a fraction in [0, 1] (or None → 1.0)."""
    if r is None:
        return 1.0
    x = float(r)
    for bound, mult in SMALL_CAP_MULTIPLIER_BREAKS:
        if x < bound:
            return float(mult)
    return float(SMALL_CAP_MULTIPLIER_TOP)


def packaged_base(m_market: float, m_min: float, m_conc: float, m_r: float) -> float:
    return float(m_r) * max(float(m_market), float(m_min), float(m_conc))


def base_rate(m_base: float, gmv: float) -> float:
    if gmv <= 0:
        return 0.0
    return float(m_base) / float(gmv)


def liquidity_addon(
    *,
    d: float | None,
    v_i: float,
    base_rate_value: float,
    d_missing: bool = False,
) -> tuple[float, str | None]:
    """Return (A_liq, flag). Missing / undefined d is treated as d ≥ 5."""
    residual = max(0.0, float(v_i)) * max(0.0, 1.0 - float(base_rate_value))
    if d_missing or d is None or (isinstance(d, float) and not math.isfinite(d)):
        return residual, "missing ADV90 treated as d≥5 (100% liquidity add-on on residual notional)"
    days = float(d)
    if days <= LIQ_D_ZERO:
        return 0.0, None
    if days >= LIQ_D_FULL:
        return residual, None
    # 0.5 < d < 5: 0.04(d-0.5) × [V × (d-0.5)/d] × (1-base_rate)
    width = days - LIQ_D_ZERO
    slice_v = float(v_i) * (width / days)
    amount = LIQ_MID_COEFF * width * slice_v * max(0.0, 1.0 - float(base_rate_value))
    return amount, None


def position_concentration_addon(
    *,
    p_i: float,
    gmv: float,
    base_rate_value: float,
    tranches: tuple[tuple[float, float, float], ...] = POSITION_CONC_TRANCHES,
) -> float:
    return residual_scheduled_dollar(p=p_i, gmv=gmv, base_rate=base_rate_value, tranches=tranches)


def sector_concentration_addon(
    *,
    p_k: float,
    gmv: float,
    base_rate_value: float,
    tranches: tuple[tuple[float, float, float], ...] = SECTOR_CONC_TRANCHES,
) -> float:
    return residual_scheduled_dollar(p=p_k, gmv=gmv, base_rate=base_rate_value, tranches=tranches)


def flat_sector_addon(v_i: float, base_rate_value: float, rate: float = SECTOR_ALL_BLANK_RATE) -> float:
    return float(rate) * max(0.0, float(v_i)) * max(0.0, 1.0 - float(base_rate_value))


def volatility_addon(
    *,
    hv90: float | None,
    v_i: float,
    base_rate_value: float,
    missing: bool = False,
) -> tuple[float, str | None]:
    if missing or hv90 is None or (isinstance(hv90, float) and not math.isfinite(hv90)):
        return 0.0, "missing HV90: volatility add-on set to 0"
    excess = max(float(hv90) - VOL_THRESHOLD, 0.0)
    amount = VOL_RATE * excess * max(0.0, float(v_i)) * max(0.0, 1.0 - float(base_rate_value))
    return amount, None
