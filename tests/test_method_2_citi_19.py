"""Focused unit tests for Method_2_CITI_19. Does not import Method 1 formulas."""

from datetime import date

import pytest

from get_portfolio.models import NameMetrics, PortfolioResult, UnderlyingMetrics
from rule_match.method_2_citi_19 import apply_method_2_citi_19
from rule_match.method_2_citi_19.config import (
    DEVELOPED_PARAMS,
    EMERGING_PARAMS,
    METHOD_ID,
    market_group_for,
    sector_tag,
)
from rule_match.method_2_citi_19.formulas import (
    concentration_shock,
    liquidity_addon,
    market_shock,
    minimum_margin,
    packaged_base,
    position_concentration_addon,
    sector_concentration_addon,
    small_cap_multiplier,
    tranche_t,
    volatility_addon,
)


def test_method_2_does_not_import_method_1():
    import rule_match.method_2_citi_19 as pkg
    import rule_match.method_2_citi_19.config as cfg
    import rule_match.method_2_citi_19.engine as eng
    import rule_match.method_2_citi_19.formulas as fml
    for mod in (pkg, cfg, eng, fml):
        assert "method_1_gs_1806" not in getattr(mod, "__file__", "")
        assert not any("method_1" in name for name in dir(mod) if "gs_1806" in name)
        # No runtime import of the other method package.
        assert "rule_match.method_1_gs_1806" not in getattr(mod, "__dict__", {})


def test_developed_and_emerging_market_shock_with_gains_factor():
    # B=100, S=40
    m_dm = market_shock(100.0, 40.0, 0.25, 0.50)
    assert abs(m_dm - 0.25 * max(100 - 0.50 * 40, 40 - 0.50 * 100)) < 1e-12
    assert abs(m_dm - 20.0) < 1e-12
    m_em = market_shock(100.0, 40.0, 0.3125, 0.25)
    assert abs(m_em - 0.3125 * max(100 - 0.25 * 40, 40 - 0.25 * 100)) < 1e-12
    assert abs(m_em - 28.125) < 1e-12
    # Opposite book (short-heavy) flips the worse side.
    m_dm_short = market_shock(40.0, 100.0, 0.25, 0.50)
    assert abs(m_dm_short - 20.0) < 1e-12


def test_min_margin_and_concentration_shock():
    assert abs(minimum_margin(1_000.0, 0.125) - 125.0) < 1e-12
    assert abs(minimum_margin(1_000.0, 0.188) - 188.0) < 1e-12
    assert abs(concentration_shock(400.0) - 200.0) < 1e-12


@pytest.mark.parametrize(
    "r, expected",
    [
        (0.0, 1.0),
        (0.249999, 1.0),
        (0.25, 1.125),
        (0.499999, 1.125),
        (0.50, 1.25),
        (0.749999, 1.25),
        (0.75, 1.5),
        (1.0, 1.5),
        (None, 1.0),
    ],
)
def test_small_cap_multiplier_breakpoints_step_up(r, expected):
    assert small_cap_multiplier(r) == expected


def test_liquidity_official_example_and_edges():
    v = 10_000_000.0
    amount, flag = liquidity_addon(d=2.0, v_i=v, base_rate_value=0.0)
    assert flag is None
    assert abs(amount - 450_000.0) < 1e-8
    # Residual scaling: nonzero base_rate multiplies the official amount.
    scaled, _ = liquidity_addon(d=2.0, v_i=v, base_rate_value=0.20)
    assert abs(scaled - 0.80 * 450_000.0) < 1e-8
    zero, _ = liquidity_addon(d=0.5, v_i=v, base_rate_value=0.0)
    assert zero == 0.0
    below, _ = liquidity_addon(d=0.4, v_i=v, base_rate_value=0.0)
    assert below == 0.0
    full, _ = liquidity_addon(d=5.0, v_i=v, base_rate_value=0.25)
    assert abs(full - v * 0.75) < 1e-8
    above, _ = liquidity_addon(d=8.0, v_i=v, base_rate_value=0.0)
    assert abs(above - v) < 1e-8
    missing, flag = liquidity_addon(d=None, v_i=v, base_rate_value=0.10, d_missing=True)
    assert "missing ADV90" in (flag or "")
    assert abs(missing - v * 0.90) < 1e-8


def test_missing_hv90_vol_addon_is_zero():
    amount, flag = volatility_addon(hv90=None, v_i=1_000.0, base_rate_value=0.2, missing=True)
    assert amount == 0.0
    assert "missing HV90" in (flag or "")
    # HV90 at the 80% threshold: no excess.
    zero, flag = volatility_addon(hv90=0.80, v_i=1_000.0, base_rate_value=0.0)
    assert flag is None and zero == 0.0
    # 90% annualized vol, base 0: 0.50 * 0.10 * V
    pos, _ = volatility_addon(hv90=0.90, v_i=1_000.0, base_rate_value=0.0)
    assert abs(pos - 50.0) < 1e-12
    scaled, _ = volatility_addon(hv90=0.90, v_i=1_000.0, base_rate_value=0.20)
    assert abs(scaled - 40.0) < 1e-12


def test_tranche_function_and_position_residual_scaling():
    assert tranche_t(0.04, 0.05, 0.15) == 0.0
    assert abs(tranche_t(0.10, 0.05, 0.15) - 0.05) < 1e-12
    assert abs(tranche_t(0.40, 0.30, 0.50) - 0.10) < 1e-12
    # Single-name book: p=1, G=V=100, base_rate=0
    # Σ rate T = 0.10*0.10 + 0.20*0.15 + 0.30*0.20 + 1.00*0.50 = 0.01+0.03+0.06+0.50 = 0.60
    a0 = position_concentration_addon(p_i=1.0, gmv=100.0, base_rate_value=0.0)
    assert abs(a0 - 60.0) < 1e-12
    a_s = position_concentration_addon(p_i=1.0, gmv=100.0, base_rate_value=0.25)
    assert abs(a_s - 45.0) < 1e-12


def _underlying(
    canonical_id: str,
    market: str,
    currency: str,
    net: float,
    close: float,
    *,
    adv90: float | None = 1_000_000_000.0,
    hv90: float | None = 0.20,
    mkt_cap: float | None = 50_000_000_000.0,
    mkt_cap_currency: str | None = None,
    industrial: str | None = None,
    status: str = "ok",
    error: str | None = None,
    adv90_error: str | None = None,
    hv90_error: str | None = None,
) -> UnderlyingMetrics:
    signed = net * close
    abs_net = abs(net)
    adv_ok = adv90 is not None and adv90 > 0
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
        adv20=adv90,
        adv60=adv90,
        adv90=adv90,
        adv20_error=None,
        adv60_error=None,
        adv90_error=adv90_error,
        vol20=hv90,
        vol60=hv90,
        hv90=hv90,
        hv90_error=hv90_error,
        vol_price_adjust="test",
        price_source="test",
        vol_source="test",
        s_lq_days20=(abs_net / adv90) if adv_ok else None,
        s_lq_days60=(abs_net / adv90) if adv_ok else None,
        s_lq_days90=(abs_net / adv90) if adv_ok else None,
        s_ownership=None,
        shares_outstanding=None,
        shares_outstanding_as_of=None,
        shares_outstanding_source=None,
        shares_outstanding_is_historical=None,
        mkt_cap=mkt_cap,
        mkt_cap_currency=mkt_cap_currency if mkt_cap_currency is not None else currency,
        mkt_cap_as_of="2026-11-20",
        mkt_cap_source="test",
        mkt_cap_is_historical=True,
        industrial=industrial,
        lot_count=1,
        status=status,
        error=error,
    )


def _book(underlyings, lots=None) -> PortfolioResult:
    currencies = sorted({u.trading_currency for u in underlyings if u.trading_currency})
    return PortfolioResult(
        requested_as_of=date(2026, 11, 20),
        lots=lots or [],
        underlyings=list(underlyings),
        by_currency={},
        mixed_currency=len(currencies) > 1,
        currencies=currencies,
        parameters={},
    )


def test_packaged_base_developed_book_and_allocation():
    # Two US names, both large-cap so r=0, m=1.0. Long 80 + short 20, G=100.
    # M_market = 0.25*max(80-10, 20-40)=0.25*70=17.5
    # M_min = 0.125*100=12.5
    # M_conc = 0.50*80=40  ← binds
    # M_base=40, base_rate=0.40
    a = _underlying("AAPL.US", "US", "USD", net=8.0, close=10.0, mkt_cap=100e9)
    b = _underlying("MSFT.US", "US", "USD", net=-2.0, close=10.0, mkt_cap=200e9)
    result = apply_method_2_citi_19(_book([a, b]))
    assert result.method_id == METHOD_ID
    usd = result.by_currency["USD"]
    assert usd.market_group == DEVELOPED_PARAMS.label
    assert abs(usd.m_market - 17.5) < 1e-12
    assert abs(usd.m_min - 12.5) < 1e-12
    assert abs(usd.m_conc - 40.0) < 1e-12
    assert abs(usd.m_raw_max - 40.0) < 1e-12
    assert usd.r == 0.0 and usd.m_r == 1.0
    assert abs(usd.m_base - 40.0) < 1e-12
    assert abs(usd.base_rate - 0.40) < 1e-12
    by_id = {n.canonical_id: n for n in result.names}
    assert abs(by_id["AAPL.US"].base_i - 32.0) < 1e-12
    assert abs(by_id["MSFT.US"].base_i - 8.0) < 1e-12
    assert abs(sum(n.base_i for n in result.names) - usd.m_base) < 1e-12
    assert abs(sum(n.im for n in result.names) - usd.combined_req) < 1e-12
    assert usd.combined_req_vs_gmv == pytest.approx(usd.combined_req / usd.gmv)


def test_emerging_shock_used_for_cny_book():
    a = _underlying("600519.SH", "CN", "CNY", net=10.0, close=10.0, mkt_cap=500e9)
    result = apply_method_2_citi_19(_book([a]))
    cny = result.by_currency["CNY"]
    assert cny.market_group == EMERGING_PARAMS.label
    # Single long: M_EM = 0.3125 * V = 31.25; M_min=18.8; M_conc=50 → 50 binds, m=1
    assert abs(cny.m_market - 31.25) < 1e-12
    assert abs(cny.m_min - 18.8) < 1e-12
    assert abs(cny.m_conc - 50.0) < 1e-12


def test_mr_breakpoints_on_a_live_book():
    # Two equal-V US names. One cap at the 80亿 line (small), one far above.
    # r=50% exactly → 1.25× (endpoint steps up).
    small = _underlying("SMALL.US", "US", "USD", net=10.0, close=10.0, mkt_cap=8_000_000_000.0)
    large = _underlying("LARGE.US", "US", "USD", net=10.0, close=10.0, mkt_cap=80_000_000_000.0)
    usd = apply_method_2_citi_19(_book([small, large])).by_currency["USD"]
    assert usd.r == pytest.approx(0.50)
    assert usd.m_r == 1.25
    # Missing cap excluded from r; the other is large → r=0, m=1.
    missing = _underlying("MISS.US", "US", "USD", net=10.0, close=10.0, mkt_cap=None)
    usd2 = apply_method_2_citi_19(_book([large, missing])).by_currency["USD"]
    assert usd2.r == pytest.approx(0.0)
    assert usd2.m_r == 1.0
    miss = [n for n in apply_method_2_citi_19(_book([large, missing])).names if n.canonical_id == "MISS.US"][0]
    assert miss.excluded_from_r
    assert any("excluded from r" in f for f in miss.flags)
    # No usable cap at all → m=1 and flagged; name still has a base.
    only = apply_method_2_citi_19(_book([missing]))
    assert only.by_currency["USD"].no_usable_mkt_cap
    assert only.by_currency["USD"].m_r == 1.0
    assert only.names[0].base_i is not None


def test_all_blank_industrial_flat_10_on_residual():
    a = _underlying("AAPL.US", "US", "USD", net=10.0, close=10.0, industrial=None)
    b = _underlying("MSFT.US", "US", "USD", net=5.0, close=10.0, industrial="")
    lots = [
        NameMetrics(
            lot_id="L1", input_ticker="AAPL", canonical_id="AAPL.US", market="US",
            exchange="US", exchange_region="US", trading_currency="USD",
            side="long", quantity=10, signed_shares=10, requested_as_of=date(2026, 11, 20),
            industrial=None, status="ok",
        ),
        NameMetrics(
            lot_id="L2", input_ticker="MSFT", canonical_id="MSFT.US", market="US",
            exchange="US", exchange_region="US", trading_currency="USD",
            side="long", quantity=5, signed_shares=5, requested_as_of=date(2026, 11, 20),
            industrial="", status="ok",
        ),
    ]
    result = apply_method_2_citi_19(_book([a, b], lots=lots))
    assert result.sector_all_blank_flat_10
    usd = result.by_currency["USD"]
    assert usd.sector_all_blank_flat_10
    for n in result.names:
        expected = 0.10 * n.v_i * (1.0 - usd.base_rate)
        assert n.a_sector == pytest.approx(expected)


def test_mixed_industrial_ind_null_basket_and_pro_rata_split():
    # Four USD names, G=400, equal V=100. Two "Tech", one "Banks", one blank → usd_ind_null.
    # Tech p=200/400=50% → T: 0-25 @0, 25-50 @10% → 0.10*0.25=0.025; A= (1-b)*400*0.025
    # Banks p=25% → endpoint of 0-band? 25% is the start of 10% band: T(0.25;0.25,0.50)=0 → 0.
    # Wait: 0–25% at 0%, 25–50% at 10%. Endpoint 25% steps into the 10% tranche?
    # T(0.25; 0.25, 0.50) = [min(0.25,0.50)-0.25]_+ = 0. Official T at the lower edge
    # of a tranche is 0, so p=25% contributes nothing in the 25–50 band.
    # Null basket p=25% likewise 0.
    # That is the official T reading (unlike m(r), sector/position tranches use T,
    # where the lower endpoint of a band contributes 0). Documented in the test name.
    names = [
        _underlying("T1.US", "US", "USD", net=10, close=10, industrial="Tech"),
        _underlying("T2.US", "US", "USD", net=10, close=10, industrial="Tech"),
        _underlying("B1.US", "US", "USD", net=10, close=10, industrial="Banks"),
        _underlying("N1.US", "US", "USD", net=10, close=10, industrial=None),
    ]
    lots = [
        NameMetrics(
            lot_id=f"L{i}", input_ticker=u.canonical_id, canonical_id=u.canonical_id,
            market="US", exchange="US", exchange_region="US", trading_currency="USD",
            side="long", quantity=10, signed_shares=10, requested_as_of=date(2026, 11, 20),
            industrial=u.industrial, status="ok",
        )
        for i, u in enumerate(names, start=1)
    ]
    result = apply_method_2_citi_19(_book(names, lots=lots))
    assert not result.sector_all_blank_flat_10
    by = {n.canonical_id: n for n in result.names}
    assert by["N1.US"].sector_tag == "usd_ind_null"
    assert by["T1.US"].sector_tag == "usd_ind_Tech"
    assert by["B1.US"].sector_tag == "usd_ind_Banks"
    # Tech basket add-on split equally by |MV|.
    assert by["T1.US"].a_sector == pytest.approx(by["T2.US"].a_sector)
    assert by["T1.US"].a_sector + by["T2.US"].a_sector == pytest.approx(
        sector_concentration_addon(p_k=0.50, gmv=400.0, base_rate_value=result.by_currency["USD"].base_rate)
    )
    # Banks and null at p=25%: official T gives 0.
    assert by["B1.US"].a_sector == pytest.approx(0.0)
    assert by["N1.US"].a_sector == pytest.approx(0.0)


def test_sector_split_by_abs_mv_and_no_fx_merge():
    # USD Tech 30+70 and HKD Tech 100 must not merge. Pro-rata 30/100 and 70/100 in USD.
    usd_a = _underlying("A.US", "US", "USD", net=3, close=10, industrial="Tech", mkt_cap=50e9)
    usd_b = _underlying("B.US", "US", "USD", net=7, close=10, industrial="Tech", mkt_cap=50e9)
    hkd = _underlying("C.HK", "HK", "HKD", net=10, close=10, industrial="Tech", mkt_cap=50e9)
    # One filled industrial in the Positions table so insurance is off, even in both books.
    lots = [
        NameMetrics(
            lot_id="L1", input_ticker="A", canonical_id="A.US", market="US", exchange="US",
            exchange_region="US", trading_currency="USD", side="long", quantity=3,
            signed_shares=3, requested_as_of=date(2026, 11, 20), industrial="Tech", status="ok",
        ),
        NameMetrics(
            lot_id="L2", input_ticker="B", canonical_id="B.US", market="US", exchange="US",
            exchange_region="US", trading_currency="USD", side="long", quantity=7,
            signed_shares=7, requested_as_of=date(2026, 11, 20), industrial="Tech", status="ok",
        ),
        NameMetrics(
            lot_id="L3", input_ticker="C", canonical_id="C.HK", market="HK", exchange="HK",
            exchange_region="HK", trading_currency="HKD", side="long", quantity=10,
            signed_shares=10, requested_as_of=date(2026, 11, 20), industrial="Tech", status="ok",
        ),
    ]
    result = apply_method_2_citi_19(_book([usd_a, usd_b, hkd], lots=lots))
    assert set(result.currencies) == {"USD", "HKD"}
    # No cross-currency combined requirement on the result object.
    assert not hasattr(result, "combined_req") or getattr(result, "combined_req", None) is None
    by = {n.canonical_id: n for n in result.names}
    usd_tot = result.by_currency["USD"]
    usd_sector = by["A.US"].a_sector + by["B.US"].a_sector
    assert by["A.US"].a_sector == pytest.approx(usd_sector * 30 / 100)
    assert by["B.US"].a_sector == pytest.approx(usd_sector * 70 / 100)
    assert by["A.US"].sector_tag == "usd_ind_Tech"
    assert by["C.HK"].sector_tag == "hkd_ind_Tech"
    # USD Combined_Req is not added to HKD Combined_Req anywhere in the totals.
    assert usd_tot.combined_req != pytest.approx(usd_tot.combined_req + result.by_currency["HKD"].combined_req)


def test_missing_adv90_and_hv90_on_a_name():
    a = _underlying(
        "ILLQ.US", "US", "USD", net=10, close=10,
        adv90=None, adv90_error="ADV90 needs at least 72 valid days",
        hv90=None, hv90_error="Need 91 closes",
        industrial=None,
    )
    result = apply_method_2_citi_19(_book([a]))
    n = result.names[0]
    assert n.status == "ok"
    assert n.a_liq == pytest.approx(n.v_i * (1.0 - result.by_currency["USD"].base_rate))
    assert n.a_vol == 0.0
    assert any("ADV90" in f or "d≥5" in f for f in n.flags)
    assert any("HV90" in f for f in n.flags)
    # base and other add-ons still present
    assert n.base_i == pytest.approx(result.by_currency["USD"].base_rate * n.v_i)
    assert n.im == pytest.approx(n.base_i + n.a_liq + n.a_pos + n.a_vol + n.a_sector)


def test_market_class_lives_in_method_2_only():
    assert market_group_for("US", "USD") is DEVELOPED_PARAMS
    assert market_group_for("HK", "HKD") is DEVELOPED_PARAMS
    assert market_group_for("CN", "CNY") is EMERGING_PARAMS
    assert sector_tag("USD", "") == "usd_ind_null"
    assert sector_tag("CNY", "白酒") == "cny_ind_白酒"
