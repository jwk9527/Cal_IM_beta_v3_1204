"""Local qty / weight tweaks on a locked book. No fetch. No FX."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np

from get_portfolio.models import PortfolioResult, UnderlyingMetrics
from get_portfolio.rebuild import rebuild_portfolio_from_quantities, _usable_close

QTY_STEP = 100.0
WEIGHT_STEP = 0.01  # 1 percentage point
WEIGHT_MIN = -1.0
WEIGHT_MAX = 1.0


def apply_qty_step(current: float, direction: int) -> float:
    """Add ``direction * 100`` to the current signed quantity. Crossing 0 flips the side."""
    if direction not in (-1, 1):
        raise ValueError("direction must be +1 (up) or -1 (down).")
    return float(current) + direction * QTY_STEP


def clamp_weight(weight: float) -> tuple[float, bool]:
    """Clamp a decimal weight to [-1, 1]. Returns (clamped, was_clamped)."""
    value = float(weight)
    if not np.isfinite(value):
        return 0.0, True
    clamped = min(WEIGHT_MAX, max(WEIGHT_MIN, value))
    return clamped, clamped != value


def apply_weight_step(current: float, direction: int) -> tuple[float, bool]:
    """Add ``direction * 1%`` and clamp to [-1, 1]. Returns (new_weight, was_clamped)."""
    if direction not in (-1, 1):
        raise ValueError("direction must be +1 (up) or -1 (down).")
    return clamp_weight(float(current) + direction * WEIGHT_STEP)


def remap_values(
    previous: Mapping[str, float],
    canonical_ids: list[str],
    *,
    first_init: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Keep values for names still present, drop missing names, add new names at 0.

    If ``previous`` is empty and ``first_init`` is provided (qty mode's first
    visit), initialise from that mapping instead of zeros.
    """
    ids = list(canonical_ids)
    if not previous and first_init is not None:
        return {cid: float(first_init.get(cid, 0.0)) for cid in ids}
    return {cid: float(previous[cid]) if cid in previous else 0.0 for cid in ids}


def initial_qty_from_book(portfolio: PortfolioResult) -> dict[str, float]:
    return {u.canonical_id: float(u.net_signed_shares or 0.0) for u in portfolio.underlyings}


def zeros_for_book(portfolio: PortfolioResult) -> dict[str, float]:
    return {u.canonical_id: 0.0 for u in portfolio.underlyings}


@dataclass(frozen=True)
class CurrencySleeve:
    trading_currency: str
    nav: float | None
    nav_valid: bool
    w_long: float
    w_short: float
    w_cash: float
    cash_amount: float | None
    identity_holds: bool

    def to_dict(self) -> dict:
        return {
            "trading_currency": self.trading_currency,
            "nav": self.nav,
            "nav_valid": self.nav_valid,
            "w_long": self.w_long,
            "w_short": self.w_short,
            "w_cash": self.w_cash,
            "cash_amount": self.cash_amount,
            "identity_holds": self.identity_holds,
        }


def _nav_value(nav_by_ccy: Mapping[str, float], currency: str) -> float | None:
    if currency not in nav_by_ccy:
        return None
    try:
        nav = float(nav_by_ccy[currency])
    except (TypeError, ValueError):
        return None
    if not np.isfinite(nav) or nav <= 0:
        return None
    return nav


def currency_sleeves(
    portfolio: PortfolioResult,
    weights: Mapping[str, float],
    nav_by_ccy: Mapping[str, float],
) -> dict[str, CurrencySleeve]:
    """Accounting identity: w_long − w_short + w_cash = 1, per listing currency.

    w_long / w_short are sums of absolute stock weights. Cash is a residual
    only and is not a Method 1 / Method 2 position.
    """
    by_ccy: dict[str, list[UnderlyingMetrics]] = {}
    for u in portfolio.underlyings:
        if u.trading_currency:
            by_ccy.setdefault(u.trading_currency, []).append(u)

    out: dict[str, CurrencySleeve] = {}
    for ccy, rows in by_ccy.items():
        w_long = 0.0
        w_short = 0.0
        for u in rows:
            raw, _ = clamp_weight(weights.get(u.canonical_id, 0.0))
            if raw > 0:
                w_long += raw
            elif raw < 0:
                w_short += -raw
        w_cash = 1.0 - w_long + w_short
        identity = abs((w_long - w_short + w_cash) - 1.0) <= 1e-12
        nav = _nav_value(nav_by_ccy, ccy)
        cash_amount = (w_cash * nav) if nav is not None else None
        out[ccy] = CurrencySleeve(
            trading_currency=ccy,
            nav=nav,
            nav_valid=nav is not None,
            w_long=w_long,
            w_short=w_short,
            w_cash=w_cash,
            cash_amount=cash_amount,
            identity_holds=identity,
        )
    return out


def weights_to_signed_shares(
    portfolio: PortfolioResult,
    weights: Mapping[str, float],
    nav_by_ccy: Mapping[str, float],
) -> dict[str, float]:
    """Q_i = w_i * NAV_ccy / P_i. Full precision. Do not invent shares if close is missing/0.

    Currencies with missing or non-positive NAV are left at 0 shares (IM is
    not run for that currency). Weights are clamped to [-1, 1].
    """
    shares: dict[str, float] = {}
    for u in portfolio.underlyings:
        nav = _nav_value(nav_by_ccy, u.trading_currency)
        w, _ = clamp_weight(weights.get(u.canonical_id, 0.0))
        close = _usable_close(u.close)
        if nav is None or close is None:
            shares[u.canonical_id] = 0.0
            continue
        shares[u.canonical_id] = w * nav / close
    return shares


def rebuild_from_weights(
    portfolio: PortfolioResult,
    weights: Mapping[str, float],
    nav_by_ccy: Mapping[str, float],
) -> PortfolioResult:
    shares = weights_to_signed_shares(portfolio, weights, nav_by_ccy)
    return rebuild_portfolio_from_quantities(portfolio, shares)
