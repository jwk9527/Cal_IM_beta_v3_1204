"""Apply Method_2_CITI_19 to a step-1 PortfolioResult. Does not re-fetch market data.

This module must not import method_1_gs_1806 or its config.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Iterable

from get_portfolio.models import PortfolioResult, UnderlyingMetrics, normalize_industrial
from rule_match.method_2_citi_19.config import (
    CURRENCY_ORDER,
    METHOD_ID,
    market_group_for,
    parameters_used,
    sector_tag,
    small_cap_line_for,
)
from rule_match.method_2_citi_19.formulas import (
    base_rate as _base_rate,
    concentration_shock,
    flat_sector_addon,
    liquidity_addon,
    market_shock,
    minimum_margin,
    packaged_base,
    position_concentration_addon,
    sector_concentration_addon,
    small_cap_multiplier,
    volatility_addon,
)
from rule_match.method_2_citi_19.models import M2CurrencyTotal, M2NameResult, M2Result


def residual_side(net_signed_shares: float) -> str:
    if net_signed_shares > 0:
        return "long"
    if net_signed_shares < 0:
        return "short"
    return "flat"


def positions_all_blank_industrial(portfolio: PortfolioResult) -> bool:
    """Insurance trigger: every name in the Positions table has empty Industrial.

    Prefer the lot (input) table when it is present; fall back to underlyings
    for fixtures / snapshots that only carry net names.
    """
    rows = list(portfolio.lots or [])
    if rows:
        return all(not normalize_industrial(r.industrial) for r in rows)
    return all(not normalize_industrial(u.industrial) for u in portfolio.underlyings or [])


def _usable_mkt_cap(u: UnderlyingMetrics, trading_currency: str, flags: list[str]) -> float | None:
    """Positive finite cap in the listing currency. No FX; currency mismatch is unusable for r."""
    cap = u.mkt_cap
    if cap is None or not math.isfinite(float(cap)) or float(cap) <= 0:
        flags.append("excluded from r (missing or non-positive mkt_cap)")
        return None
    cap_ccy = (u.mkt_cap_currency or "").strip().upper()
    book_ccy = (trading_currency or "").strip().upper()
    if cap_ccy and book_ccy and cap_ccy != book_ccy:
        flags.append(
            f"excluded from r (mkt_cap_currency {cap_ccy} ≠ listing {book_ccy}; no FX)"
        )
        return None
    return float(cap)


def _is_small_cap(cap: float, market: str, currency: str) -> bool | None:
    line = small_cap_line_for(market, currency)
    if line is None:
        return None
    return cap <= line


def _v_i(u: UnderlyingMetrics) -> float | None:
    if u.signed_mv is None or not math.isfinite(float(u.signed_mv)):
        return None
    return abs(float(u.signed_mv))


def _book_market_params(rows: list[UnderlyingMetrics], currency: str):
    """One market group per currency book. Flag if names disagree (should not happen)."""
    params_list = [market_group_for(u.market, u.trading_currency or currency) for u in rows]
    if not params_list:
        return market_group_for("", currency), []
    head = params_list[0]
    notes: list[str] = []
    if any(p.label != head.label for p in params_list):
        # A currency book is expected to be a single listing market. Use the
        # currency-level class and record the disagreement.
        head = market_group_for("", currency)
        notes.append(
            f"{currency}: mixed listing markets in one currency book; "
            f"using currency-level class {head.label}."
        )
    unknown = [
        u.canonical_id
        for u in rows
        if (u.market or "").strip().upper()
        not in {"US", "HK", "CN"}
        and (u.trading_currency or currency or "").strip().upper() not in {"USD", "HKD", "CNY"}
    ]
    if unknown:
        notes.append(
            f"{currency}: unrecognized listing for {', '.join(unknown)}; "
            f"treated as {head.label}."
        )
    return head, notes


def apply_method_2_citi_19(portfolio: PortfolioResult) -> M2Result:
    """Consume a step-1 PortfolioResult; do not re-fetch market data."""
    all_blank = positions_all_blank_industrial(portfolio)
    names: list[M2NameResult] = []
    by_ccy: dict[str, M2CurrencyTotal] = {}

    grouped: dict[str, list[UnderlyingMetrics]] = defaultdict(list)
    for u in portfolio.underlyings:
        grouped[u.trading_currency or ""].append(u)

    for ccy, rows in grouped.items():
        book_names, total = _apply_currency_book(ccy, rows, all_blank=all_blank)
        names.extend(book_names)
        by_ccy[ccy] = total

    names.sort(key=lambda r: (_currency_sort_key(r.trading_currency), r.canonical_id))
    by_ccy = dict(sorted(by_ccy.items(), key=lambda kv: _currency_sort_key(kv[0])))
    currencies = [c for c in by_ccy if c]
    return M2Result(
        method_id=METHOD_ID,
        names=names,
        by_currency=by_ccy,
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters=parameters_used(),
        sector_all_blank_flat_10=all_blank,
        cross_currency_note="",
    )


def _currency_sort_key(ccy: str) -> tuple[int, str]:
    if ccy in CURRENCY_ORDER:
        return (CURRENCY_ORDER.index(ccy), ccy)
    return (len(CURRENCY_ORDER), ccy or "")


def _apply_currency_book(
    currency: str,
    rows: list[UnderlyingMetrics],
    *,
    all_blank: bool,
) -> tuple[list[M2NameResult], M2CurrencyTotal]:
    ok_u = [u for u in rows if u.status == "ok" and _v_i(u) is not None]
    err_u = [u for u in rows if u not in ok_u]
    notes: list[str] = []

    gmv = float(sum(_v_i(u) or 0.0 for u in ok_u))
    long_n = float(sum((_v_i(u) or 0.0) for u in ok_u if (u.signed_mv or 0.0) > 0))
    short_n = float(sum((_v_i(u) or 0.0) for u in ok_u if (u.signed_mv or 0.0) < 0))
    # Flat names (signed_mv == 0) contribute 0 to both sides.

    group, group_notes = _book_market_params(ok_u or rows, currency)
    notes.extend(group_notes)

    m_market = market_shock(long_n, short_n, group.shock_rate, group.gains_factor) if ok_u else 0.0
    m_min = minimum_margin(gmv, group.min_margin_rate)
    max_v = max((_v_i(u) or 0.0) for u in ok_u) if ok_u else 0.0
    m_conc = concentration_shock(max_v)
    m_raw = max(m_market, m_min, m_conc)

    # Small-cap ratio r: usable caps only, in both numerator and denominator.
    r_num = 0.0
    r_den = 0.0
    cap_flags: dict[str, list[str]] = {}
    small_flags: dict[str, bool | None] = {}
    excluded_ids: list[str] = []
    for u in ok_u:
        flags: list[str] = []
        cap = _usable_mkt_cap(u, currency, flags)
        cap_flags[u.canonical_id] = flags
        if cap is None:
            excluded_ids.append(u.canonical_id)
            small_flags[u.canonical_id] = None
            continue
        v = _v_i(u) or 0.0
        r_den += v
        is_small = _is_small_cap(cap, u.market, currency)
        small_flags[u.canonical_id] = is_small
        if is_small:
            r_num += v
        elif is_small is None:
            flags.append("mkt_cap present but no small-cap line for this listing; excluded from r")
            excluded_ids.append(u.canonical_id)
            r_den -= v

    no_usable = r_den <= 0
    if no_usable:
        r = None
        m_r = 1.0
        notes.append(f"{currency}: no usable mkt_cap in this book; m(r) = 1.0×.")
    else:
        r = r_num / r_den
        m_r = small_cap_multiplier(r)

    m_base = packaged_base(m_market, m_min, m_conc, m_r) if ok_u else 0.0
    rate = _base_rate(m_base, gmv)

    # Sector baskets (after packaged base is known, because add-ons use residual).
    sector_alloc: dict[str, float] = {}
    sector_baskets: list[dict] = []
    if all_blank:
        for u in ok_u:
            sector_alloc[u.canonical_id] = flat_sector_addon(_v_i(u) or 0.0, rate)
        notes.append(
            f"{currency}: all Positions Industrial blank — flat 10% sector add-on on residual notional."
        )
    else:
        baskets: dict[str, list[UnderlyingMetrics]] = defaultdict(list)
        for u in ok_u:
            industry = normalize_industrial(u.industrial)
            baskets[sector_tag(currency, industry)].append(u)
        for tag, members in sorted(baskets.items()):
            n_k = float(sum(_v_i(u) or 0.0 for u in members))
            p_k = (n_k / gmv) if gmv > 0 else 0.0
            a_k = sector_concentration_addon(p_k=p_k, gmv=gmv, base_rate_value=rate)
            sector_baskets.append(
                {
                    "sector_tag": tag,
                    "n_k": n_k,
                    "p_k": p_k,
                    "a_sector": a_k,
                    "names": [u.canonical_id for u in members],
                }
            )
            for u in members:
                v = _v_i(u) or 0.0
                sector_alloc[u.canonical_id] = (a_k * (v / n_k)) if n_k > 0 else 0.0

    name_rows: list[M2NameResult] = []
    for u in ok_u:
        flags = list(cap_flags.get(u.canonical_id) or [])
        v = _v_i(u) or 0.0
        residual = v * max(0.0, 1.0 - rate)
        p_i = (v / gmv) if gmv > 0 else 0.0
        industry = normalize_industrial(u.industrial) or None
        tag = None if all_blank else sector_tag(currency, industry or "")

        d = u.s_lq_days90
        d_missing = d is None or (isinstance(d, float) and not math.isfinite(d))
        # Also treat non-positive ADV90 as missing even if a stale ratio is present.
        if u.adv90 is None or (isinstance(u.adv90, float) and (not math.isfinite(u.adv90) or u.adv90 <= 0)):
            d_missing = True
            d = None
        a_liq, liq_flag = liquidity_addon(d=d, v_i=v, base_rate_value=rate, d_missing=d_missing)
        if liq_flag:
            reason = u.adv90_error or liq_flag
            flags.append(reason if "missing ADV90" in reason or "d≥5" in reason else f"missing ADV90: {reason}")

        a_pos = position_concentration_addon(p_i=p_i, gmv=gmv, base_rate_value=rate)

        hv_missing = u.hv90 is None or (isinstance(u.hv90, float) and not math.isfinite(u.hv90))
        a_vol, vol_flag = volatility_addon(hv90=u.hv90, v_i=v, base_rate_value=rate, missing=hv_missing)
        if vol_flag:
            reason = u.hv90_error or vol_flag
            flags.append(reason if "missing HV90" in reason else f"missing HV90: {reason}")

        a_sector = sector_alloc.get(u.canonical_id, 0.0)
        base_i = rate * v
        im = base_i + a_liq + a_pos + a_vol + a_sector
        name_rows.append(
            M2NameResult(
                canonical_id=u.canonical_id,
                market=u.market,
                trading_currency=currency,
                residual_side=residual_side(u.net_signed_shares),
                net_signed_shares=u.net_signed_shares,
                abs_net_shares=u.abs_net_shares,
                used_as_of=u.used_as_of,
                close=u.close,
                signed_mv=u.signed_mv,
                v_i=v,
                residual_notional=residual,
                industrial=industry,
                sector_tag=tag,
                adv90=u.adv90,
                d_i=None if d_missing else d,
                hv90=u.hv90,
                mkt_cap=u.mkt_cap,
                mkt_cap_currency=u.mkt_cap_currency,
                excluded_from_r=u.canonical_id in excluded_ids,
                is_small_cap=small_flags.get(u.canonical_id),
                base_i=base_i,
                a_liq=a_liq,
                a_pos=a_pos,
                a_vol=a_vol,
                a_sector=a_sector,
                im=im,
                im_pct_of_v=(im / v) if v else None,
                flags=flags,
                status="ok",
                notes=list(u.notes or []),
            )
        )

    for u in err_u:
        name_rows.append(
            M2NameResult(
                canonical_id=u.canonical_id,
                market=u.market,
                trading_currency=currency,
                residual_side=residual_side(u.net_signed_shares or 0.0),
                net_signed_shares=u.net_signed_shares,
                abs_net_shares=u.abs_net_shares,
                used_as_of=u.used_as_of,
                close=u.close,
                signed_mv=u.signed_mv,
                v_i=_v_i(u),
                residual_notional=None,
                industrial=normalize_industrial(u.industrial) or None,
                sector_tag=None,
                adv90=u.adv90,
                d_i=u.s_lq_days90,
                hv90=u.hv90,
                mkt_cap=u.mkt_cap,
                mkt_cap_currency=u.mkt_cap_currency,
                excluded_from_r=True,
                is_small_cap=None,
                base_i=None,
                a_liq=None,
                a_pos=None,
                a_vol=None,
                a_sector=None,
                im=None,
                im_pct_of_v=None,
                flags=["excluded from IM (no usable signed_mv or step-1 error)"],
                status="error",
                error=u.error or "No usable signed_mv for Method 2.",
                notes=list(u.notes or []),
            )
        )

    name_rows.sort(key=lambda r: r.canonical_id)
    ok_names = [n for n in name_rows if n.status == "ok" and n.im is not None]
    combined = float(sum(n.im or 0.0 for n in ok_names)) if ok_names else (0.0 if not name_rows else None)
    if err_u:
        notes.append(
            f"{currency}: {len(err_u)} name(s) excluded from IM "
            f"({', '.join(u.canonical_id for u in err_u)})."
        )
    vs_gmv = (combined / gmv) if (combined is not None and gmv > 0) else None

    total = M2CurrencyTotal(
        trading_currency=currency,
        market_group=group.label,
        shock_rate=group.shock_rate,
        gains_factor=group.gains_factor,
        n_names=len(name_rows),
        n_ok=len(ok_names),
        n_error=len(err_u),
        gmv=gmv if ok_u else (0.0 if not rows else None),
        long_notional=long_n,
        short_notional=short_n,
        m_market=m_market if ok_u else None,
        m_min=m_min if ok_u else None,
        m_conc=m_conc if ok_u else None,
        m_raw_max=m_raw if ok_u else None,
        r=r if ok_u else None,
        m_r=m_r,
        no_usable_mkt_cap=no_usable,
        m_base=m_base if ok_u else None,
        base_rate=rate,
        sector_all_blank_flat_10=all_blank,
        combined_req=combined,
        combined_req_vs_gmv=vs_gmv,
        notes=notes,
        sector_baskets=sector_baskets,
    )
    return name_rows, total


def currency_sort_key(ccy: str) -> tuple[int, str]:
    return _currency_sort_key(ccy)


def present_currencies(currencies: Iterable[str]) -> list[str]:
    """Fixed display order of currencies that actually appear in the book."""
    seen = {c for c in currencies if c}
    ordered = [c for c in CURRENCY_ORDER if c in seen]
    rest = sorted(seen - set(CURRENCY_ORDER))
    return ordered + rest
