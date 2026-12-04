"""Rebuild a locked step-1 book after local quantity changes. No fetch, no cache, no network."""

from __future__ import annotations

from dataclasses import replace
from typing import Mapping

import numpy as np

from get_portfolio.engine import CROSS_CURRENCY_NOTE, _apply_underlying_ratios
from get_portfolio.metrics import (
    liquidity_days,
    metrics_for_currency_book,
    ownership_ratio,
    signed_market_value,
)
from get_portfolio.models import NameMetrics, PortfolioResult, UnderlyingMetrics


def _usable_close(close: float | None) -> float | None:
    if close is None:
        return None
    try:
        value = float(close)
    except (TypeError, ValueError):
        return None
    if not np.isfinite(value) or value == 0:
        return None
    return value


def _missing_mv_note(canonical_id: str, close: float | None) -> str:
    if close is None:
        return f"{canonical_id}: close is missing; market value cannot be computed."
    return f"{canonical_id}: close is 0 or unusable; market value cannot be computed."


def _side_from_signed(signed_shares: float) -> str:
    if signed_shares < 0:
        return "short"
    return "long"


def _with_size_fields(u: UnderlyingMetrics, signed_shares: float) -> UnderlyingMetrics:
    """Copy market fields; recompute only size-dependent metrics."""
    qty = float(signed_shares)
    abs_net = abs(qty)
    close = u.close
    usable = _usable_close(close)
    signed_mv = signed_market_value(qty, usable) if usable is not None else None
    notes = [n for n in (u.notes or []) if "market value cannot be computed" not in n]
    if signed_mv is None and u.status == "ok":
        notes.append(_missing_mv_note(u.canonical_id, close))
    return replace(
        u,
        net_signed_shares=qty,
        abs_net_shares=abs_net,
        signed_mv=signed_mv,
        s_lq_days20=liquidity_days(abs_net, u.adv20),
        s_lq_days60=liquidity_days(abs_net, u.adv60),
        s_lq_days90=liquidity_days(abs_net, u.adv90),
        s_ownership=ownership_ratio(abs_net, u.shares_outstanding),
        lot_count=1,
        notes=notes,
    )


def _lot_from_underlying(
    u: UnderlyingMetrics,
    sample: NameMetrics | None,
    requested_as_of,
) -> NameMetrics:
    qty = float(u.net_signed_shares)
    side = _side_from_signed(qty)
    if sample is not None:
        return replace(
            sample,
            lot_id=sample.lot_id or u.canonical_id,
            side=side,
            quantity=abs(qty),
            signed_shares=qty,
            signed_mv=u.signed_mv,
            industrial=u.industrial if u.industrial is not None else sample.industrial,
            net_signed_shares=u.net_signed_shares,
            abs_net_shares=u.abs_net_shares,
            s_lq_days20=u.s_lq_days20,
            s_lq_days60=u.s_lq_days60,
            s_lq_days90=u.s_lq_days90,
            s_ownership=u.s_ownership,
            notes=list(u.notes or []),
        )
    return NameMetrics(
        lot_id=u.canonical_id,
        input_ticker=u.canonical_id,
        canonical_id=u.canonical_id,
        market=u.market,
        exchange=u.exchange,
        exchange_region=u.exchange_region,
        trading_currency=u.trading_currency,
        side=side,
        quantity=abs(qty),
        signed_shares=qty,
        requested_as_of=requested_as_of,
        used_as_of=u.used_as_of,
        close=u.close,
        signed_mv=u.signed_mv,
        adv20=u.adv20,
        adv60=u.adv60,
        adv90=u.adv90,
        adv20_error=u.adv20_error,
        adv60_error=u.adv60_error,
        adv90_error=u.adv90_error,
        vol20=u.vol20,
        vol60=u.vol60,
        hv90=u.hv90,
        hv90_error=u.hv90_error,
        vol_price_adjust=u.vol_price_adjust,
        price_source=u.price_source,
        vol_source=u.vol_source,
        s_lq_days20=u.s_lq_days20,
        s_lq_days60=u.s_lq_days60,
        s_lq_days90=u.s_lq_days90,
        s_ownership=u.s_ownership,
        net_signed_shares=u.net_signed_shares,
        abs_net_shares=u.abs_net_shares,
        shares_outstanding=u.shares_outstanding,
        shares_outstanding_as_of=u.shares_outstanding_as_of,
        shares_outstanding_source=u.shares_outstanding_source,
        shares_outstanding_is_historical=u.shares_outstanding_is_historical,
        mkt_cap=u.mkt_cap,
        mkt_cap_currency=u.mkt_cap_currency,
        mkt_cap_as_of=u.mkt_cap_as_of,
        mkt_cap_source=u.mkt_cap_source,
        mkt_cap_is_historical=u.mkt_cap_is_historical,
        mkt_cap_error=u.mkt_cap_error,
        industrial=u.industrial,
        status=u.status,
        error=u.error,
        notes=list(u.notes or []),
    )


def rebuild_portfolio_from_quantities(
    portfolio: PortfolioResult,
    signed_shares_by_id: Mapping[str, float],
    *,
    default_if_missing: float = 0.0,
) -> PortfolioResult:
    """Apply new signed shares to a locked PortfolioResult without refetching.

    ``signed_shares_by_id`` is keyed by ``canonical_id``. Names still in the
    locked book but missing from the mapping receive ``default_if_missing``
    (0 by default). Names that are not in the locked book are ignored — there
    is no market data to invent.

    Size-dependent fields are recomputed: signed shares, signed_mv,
    S_Lq_Days20/60/90, S_ownership, book LMV/SMV/GMV/NMV, P_neutrality,
    P_LS_weighted_mkt_cap / vol. Market fields (close, used_as_of, ADV*,
    vol*, HV90, mkt_cap, and all source/error labels) are left unchanged.
    """
    underlyings: list[UnderlyingMetrics] = []
    sample_lots: dict[str, NameMetrics] = {}
    for lot in portfolio.lots or []:
        if lot.canonical_id not in sample_lots:
            sample_lots[lot.canonical_id] = lot
        elif lot.status == "ok" and sample_lots[lot.canonical_id].status != "ok":
            sample_lots[lot.canonical_id] = lot

    for u in portfolio.underlyings:
        if u.canonical_id in signed_shares_by_id:
            qty = float(signed_shares_by_id[u.canonical_id])
        else:
            qty = float(default_if_missing)
        underlyings.append(_with_size_fields(u, qty))

    lots = [
        _lot_from_underlying(u, sample_lots.get(u.canonical_id), portfolio.requested_as_of)
        for u in underlyings
    ]
    _apply_underlying_ratios(lots, underlyings)

    currencies = sorted(
        {u.trading_currency for u in underlyings if u.trading_currency and u.status == "ok"}
    )
    by_currency = {
        ccy: metrics_for_currency_book(
            [u for u in underlyings if u.trading_currency == ccy],
            ccy,
        )
        for ccy in currencies
    }
    mixed = len(currencies) > 1
    if mixed:
        note = CROSS_CURRENCY_NOTE
    elif currencies:
        note = (
            "All successful names share one listing trading currency; portfolio metrics "
            "are shown in that currency. No contract currency is assumed and no FX conversion is applied."
        )
    else:
        note = "No successful names; portfolio metrics are unavailable."

    return PortfolioResult(
        requested_as_of=portfolio.requested_as_of,
        lots=lots,
        underlyings=underlyings,
        by_currency=by_currency,
        mixed_currency=mixed,
        currencies=currencies,
        parameters=dict(portfolio.parameters or {}),
        cross_currency_note=note,
    )
