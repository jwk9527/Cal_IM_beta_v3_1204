"""Local qty / weight rebuilds on a locked book. No network."""

from __future__ import annotations

from datetime import date

import pytest

from demo_page.methods_registry import apply_method
from demo_page.compare_cards import figures_for_methods, m1_gmv_from_names
from get_portfolio.models import NameMetrics, PortfolioResult, UnderlyingMetrics
from get_portfolio.rebuild import rebuild_portfolio_from_quantities
from get_portfolio.tweak import (
    apply_qty_step,
    apply_weight_step,
    clamp_weight,
    currency_sleeves,
    initial_qty_from_book,
    remap_values,
    weights_to_signed_shares,
    zeros_for_book,
)
from rule_match.combined_req import build_combined_req
from rule_match.method_1_gs_1806 import apply_method_1_gs_1806
from rule_match.method_2_citi_19 import apply_method_2_citi_19


MARKET_FIELDS = (
    "close",
    "used_as_of",
    "adv20",
    "adv60",
    "adv90",
    "adv20_error",
    "adv60_error",
    "adv90_error",
    "vol20",
    "vol60",
    "hv90",
    "hv90_error",
    "mkt_cap",
    "mkt_cap_currency",
    "mkt_cap_as_of",
    "mkt_cap_source",
    "mkt_cap_error",
    "shares_outstanding",
    "shares_outstanding_as_of",
    "shares_outstanding_source",
    "price_source",
    "vol_source",
    "vol_price_adjust",
    "industrial",
)


def _underlying(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float | None,
    *,
    adv: float | None = 1_000_000_000.0,
    hv90: float | None = 0.20,
    mkt_cap: float | None = 50_000_000_000.0,
    shares_outstanding: float | None = 1_000_000_000.0,
    industrial: str | None = "Tech",
    status: str = "ok",
) -> UnderlyingMetrics:
    abs_net = abs(net)
    signed = None if close is None else net * close
    adv_ok = adv is not None and adv > 0
    return UnderlyingMetrics(
        canonical_id=canonical_id,
        market=market,
        exchange=market,
        exchange_region="test",
        trading_currency=currency,
        net_signed_shares=net,
        abs_net_shares=abs_net,
        used_as_of=date(2026, 11, 20),
        close=close,
        signed_mv=signed,
        adv20=adv,
        adv60=adv,
        adv90=adv,
        adv20_error=None,
        adv60_error=None,
        adv90_error=None,
        vol20=hv90,
        vol60=hv90,
        hv90=hv90,
        hv90_error=None,
        vol_price_adjust="test",
        price_source="test",
        vol_source="test",
        s_lq_days20=(abs_net / adv) if adv_ok else None,
        s_lq_days60=(abs_net / adv) if adv_ok else None,
        s_lq_days90=(abs_net / adv) if adv_ok else None,
        s_ownership=(abs_net / shares_outstanding) if shares_outstanding else None,
        shares_outstanding=shares_outstanding,
        shares_outstanding_as_of="2026-11-20",
        shares_outstanding_source="test",
        shares_outstanding_is_historical=True,
        mkt_cap=mkt_cap,
        mkt_cap_currency=currency,
        mkt_cap_as_of="2026-11-20",
        mkt_cap_source="test",
        mkt_cap_is_historical=True,
        mkt_cap_error=None,
        lot_count=1,
        industrial=industrial,
        status=status,
        error=None if status == "ok" else "fetch failed",
        notes=["source label preserved"],
    )


def _lot_from(u: UnderlyingMetrics) -> NameMetrics:
    qty = u.net_signed_shares
    return NameMetrics(
        lot_id=u.canonical_id,
        input_ticker=u.canonical_id,
        canonical_id=u.canonical_id,
        market=u.market,
        exchange=u.exchange,
        exchange_region=u.exchange_region,
        trading_currency=u.trading_currency,
        side="short" if qty < 0 else "long",
        quantity=abs(qty),
        signed_shares=qty,
        requested_as_of=date(2026, 11, 20),
        used_as_of=u.used_as_of,
        close=u.close,
        signed_mv=u.signed_mv,
        adv20=u.adv20,
        adv60=u.adv60,
        adv90=u.adv90,
        vol20=u.vol20,
        vol60=u.vol60,
        hv90=u.hv90,
        industrial=u.industrial,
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
        price_source=u.price_source,
        vol_source=u.vol_source,
        status=u.status,
        error=u.error,
        notes=list(u.notes or []),
    )


def _book(underlyings: list[UnderlyingMetrics]) -> PortfolioResult:
    currencies = sorted({u.trading_currency for u in underlyings if u.trading_currency})
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=[_lot_from(u) for u in underlyings],
        underlyings=underlyings,
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters={"listing_currency_only": True},
    )


def _locked_book() -> PortfolioResult:
    apple = _underlying("AAPL.US", "US", "USD", net=1_000.0, close=100.0)
    msft = _underlying("MSFT.US", "US", "USD", net=-400.0, close=50.0)
    tencent = _underlying("00700.HK", "HK", "HKD", net=500.0, close=80.0)
    ghost = _underlying("MISS.US", "US", "USD", net=200.0, close=None)
    return _book([apple, msft, tencent, ghost])


def test_rebuild_updates_size_fields_and_preserves_market_fields():
    locked = _locked_book()
    original = {u.canonical_id: u for u in locked.underlyings}
    rebuilt = rebuild_portfolio_from_quantities(
        locked,
        {"AAPL.US": 2_000.0, "MSFT.US": -100.0, "00700.HK": 500.0, "MISS.US": 200.0},
    )
    by_id = {u.canonical_id: u for u in rebuilt.underlyings}
    apple = by_id["AAPL.US"]
    assert apple.net_signed_shares == 2_000.0
    assert apple.abs_net_shares == 2_000.0
    assert apple.signed_mv == pytest.approx(200_000.0)
    assert apple.s_lq_days20 == pytest.approx(2_000.0 / 1_000_000_000.0)
    assert apple.s_lq_days60 == pytest.approx(2_000.0 / 1_000_000_000.0)
    assert apple.s_lq_days90 == pytest.approx(2_000.0 / 1_000_000_000.0)
    assert apple.s_ownership == pytest.approx(2_000.0 / 1_000_000_000.0)

    msft = by_id["MSFT.US"]
    assert msft.net_signed_shares == -100.0
    assert msft.signed_mv == pytest.approx(-5_000.0)

    usd = rebuilt.by_currency["USD"]
    # AAPL 200_000 + MSFT 5_000; MISS has no close so it is excluded from book totals.
    assert usd.lmv == pytest.approx(200_000.0)
    assert usd.smv == pytest.approx(5_000.0)
    assert usd.gmv == pytest.approx(205_000.0)
    assert usd.nmv == pytest.approx(195_000.0)
    assert usd.p_neutrality == pytest.approx(195_000.0 / 205_000.0)
    assert usd.p_ls_weighted_vol is not None
    assert usd.p_ls_weighted_mkt_cap is not None

    ghost = by_id["MISS.US"]
    assert ghost.signed_mv is None
    assert any("market value cannot be computed" in n for n in ghost.notes)

    for cid, row in by_id.items():
        src = original[cid]
        for field in MARKET_FIELDS:
            assert getattr(row, field) == getattr(src, field), field
        assert "source label preserved" in (row.notes or [])


def test_qty_buttons_and_manual_values():
    assert apply_qty_step(50.0, 1) == 150.0
    assert apply_qty_step(50.0, -1) == -50.0
    assert apply_qty_step(-30.0, 1) == 70.0
    assert apply_qty_step(0.0, -1) == -100.0

    locked = _locked_book()
    # Manual typed value (not a multiple of 100) is accepted as-is.
    rebuilt = rebuild_portfolio_from_quantities(locked, {"AAPL.US": 250.0})
    apple = next(u for u in rebuilt.underlyings if u.canonical_id == "AAPL.US")
    assert apple.net_signed_shares == 250.0
    assert apple.signed_mv == pytest.approx(25_000.0)
    # Names omitted from the mapping default to 0.
    msft = next(u for u in rebuilt.underlyings if u.canonical_id == "MSFT.US")
    assert msft.net_signed_shares == 0.0
    assert msft.signed_mv == pytest.approx(0.0)


def test_weight_step_and_clamp():
    assert apply_weight_step(0.0, 1) == (0.01, False)
    assert apply_weight_step(0.0, -1) == (-0.01, False)
    assert apply_weight_step(0.995, 1) == (1.0, True)
    assert apply_weight_step(-0.995, -1) == (-1.0, True)
    assert clamp_weight(1.5) == (1.0, True)
    assert clamp_weight(-1.2) == (-1.0, True)
    assert clamp_weight(0.4) == (0.4, False)
    assert clamp_weight(1.0) == (1.0, False)
    assert clamp_weight(-1.0) == (-1.0, False)


def test_nav_identity_and_cash_residual():
    locked = _locked_book()
    # USD: long 0.40, short 0.10 → w_cash = 1 - 0.40 + 0.10 = 0.70
    weights = {"AAPL.US": 0.40, "MSFT.US": -0.10, "00700.HK": 0.0, "MISS.US": 0.0}
    nav = {"USD": 10_000.0, "HKD": 8_000.0}
    sleeves = currency_sleeves(locked, weights, nav)
    usd = sleeves["USD"]
    assert usd.nav_valid
    assert usd.w_long == pytest.approx(0.40)
    assert usd.w_short == pytest.approx(0.10)
    assert usd.w_cash == pytest.approx(0.70)
    assert usd.w_long - usd.w_short + usd.w_cash == pytest.approx(1.0)
    assert usd.identity_holds
    assert usd.cash_amount == pytest.approx(7_000.0)

    hkd = sleeves["HKD"]
    assert hkd.w_long == 0.0 and hkd.w_short == 0.0
    assert hkd.w_cash == pytest.approx(1.0)
    assert hkd.cash_amount == pytest.approx(8_000.0)


def test_cash_is_not_added_into_combined_req():
    locked = _locked_book()
    weights = {"AAPL.US": 0.40, "MSFT.US": 0.0, "00700.HK": 0.0, "MISS.US": 0.0}
    nav = {"USD": 10_000.0}  # HKD NAV missing → that currency stays at 0 shares
    shares = weights_to_signed_shares(locked, weights, nav)
    assert shares["AAPL.US"] == pytest.approx(40.0)  # 0.40 * 10_000 / 100
    assert shares["MSFT.US"] == 0.0
    assert shares["00700.HK"] == 0.0
    assert shares["MISS.US"] == 0.0  # no close → do not invent shares

    qty_book = rebuild_portfolio_from_quantities(locked, shares)
    weight_book = rebuild_portfolio_from_quantities(locked, shares)
    assert qty_book.by_currency["USD"].gmv == pytest.approx(4_000.0)

    m1_qty = apply_method_1_gs_1806(qty_book)
    m1_wgt = apply_method_1_gs_1806(weight_book)
    block_qty = build_combined_req(qty_book, m1_qty)
    block_wgt = build_combined_req(weight_book, m1_wgt)
    usd_qty = next(b for b in block_qty.by_currency if b.trading_currency == "USD")
    usd_wgt = next(b for b in block_wgt.by_currency if b.trading_currency == "USD")
    # Same stock IM whether the sleeve is described as qty or as weight + cash.
    assert usd_wgt.combined_req == pytest.approx(usd_qty.combined_req)
    assert usd_wgt.gmv == pytest.approx(4_000.0)
    # Cash (6_000) is not added to IM or to the GMV denominator.
    assert usd_wgt.combined_req < 6_000.0
    assert usd_wgt.combined_req == pytest.approx(0.25 * 4_000.0)
    assert usd_wgt.combined_req_vs_gmv == pytest.approx(usd_wgt.combined_req / 4_000.0)

    m2 = apply_method_2_citi_19(weight_book)
    usd_m2 = m2.by_currency["USD"]
    assert usd_m2.gmv == pytest.approx(4_000.0)
    assert usd_m2.combined_req is not None
    assert usd_m2.combined_req < 6_000.0


def test_qty_and_weight_books_do_not_leak():
    locked = _locked_book()
    qty_map = initial_qty_from_book(locked)
    weight_map = zeros_for_book(locked)
    assert qty_map["AAPL.US"] == 1_000.0
    assert weight_map["AAPL.US"] == 0.0
    # Mutating the qty mapping must not change the weight mapping.
    qty_map["AAPL.US"] = 9_999.0
    assert weight_map["AAPL.US"] == 0.0
    shares_from_weights = weights_to_signed_shares(
        locked, weight_map, {"USD": 10_000.0, "HKD": 8_000.0}
    )
    assert shares_from_weights["AAPL.US"] == 0.0
    assert shares_from_weights["MSFT.US"] == 0.0
    qty_book = rebuild_portfolio_from_quantities(locked, qty_map)
    wgt_book = rebuild_portfolio_from_quantities(locked, shares_from_weights)
    apple_qty = next(u for u in qty_book.underlyings if u.canonical_id == "AAPL.US")
    apple_wgt = next(u for u in wgt_book.underlyings if u.canonical_id == "AAPL.US")
    assert apple_qty.net_signed_shares == 9_999.0
    assert apple_wgt.net_signed_shares == 0.0


def test_remap_keeps_present_names_and_adds_new_at_zero():
    previous = {"AAPL.US": 1_200.0, "GONE.US": 50.0}
    remapped = remap_values(previous, ["AAPL.US", "NEW.US"])
    assert remapped == {"AAPL.US": 1_200.0, "NEW.US": 0.0}
    first = remap_values({}, ["AAPL.US"], first_init={"AAPL.US": 1_000.0})
    assert first == {"AAPL.US": 1_000.0}


def test_figures_helper_pairs_m1_gmv_and_runs_both_methods():
    locked = rebuild_portfolio_from_quantities(_locked_book(), initial_qty_from_book(_locked_book()))
    cards, currencies, errors = figures_for_methods(locked, currencies=["USD", "HKD"])
    assert not errors
    labels = [label for label, _ in cards]
    assert labels == ["M1_GS_1806", "M2_CITI_19"]
    assert currencies == ["USD", "HKD"]
    m1_figures = dict(cards)["M1_GS_1806"]
    m1 = apply_method("M1_GS_1806", locked)
    assert m1_figures == m1_gmv_from_names(m1, locked)
    usd_req, usd_gmv, usd_vs = m1_figures["USD"]
    assert usd_gmv == pytest.approx(abs(1_000 * 100) + abs(-400 * 50))
    assert usd_vs == pytest.approx(usd_req / usd_gmv)
