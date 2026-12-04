"""Streamlit step-2 page: apply a margin method to an existing step-1 result."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from rule_match.combined_req import (
    SECTION_TITLE,
    CombinedReqResult,
    CurrencyCombinedReq,
    build_combined_req,
)
from demo_page.methods_registry import METHOD_OPTIONS, apply_method
from rule_match.excel_export import excel_bytes
from rule_match.method_1_gs_1806.config import parameters_used as m1_parameters_used
from rule_match.method_2_citi_19.config import parameters_used as m2_parameters_used
from rule_match.method_2_citi_19.engine import present_currencies
from rule_match.snapshot import OUTPUTS_DIR, latest_snapshot, list_snapshots, load_snapshot, save_snapshot


def _fmt_num(value, digits=4) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    return f"{value:,.{digits}f}"


def _fmt_pct(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    return f"{value:.2%}"


def _apply_selected(method_label: str, portfolio):
    return apply_method(method_label, portfolio)


def _render_combined_req(block: CombinedReqResult) -> None:
    """Visually prominent Combined Requirement section. Title must be visible as-is."""
    st.markdown(
        f"""
<div style="
    margin-top: 0.75rem;
    padding: 1.1rem 1.2rem 0.4rem 1.2rem;
    border: 2px solid #1f4e79;
    border-radius: 8px;
    background: #f3f7fb;
">
  <div style="font-size: 1.65rem; font-weight: 750; color: #1f4e79; letter-spacing: 0.01em;">
    {SECTION_TITLE}
  </div>
  <div style="font-size: 0.95rem; color: #334; margin: 0.35rem 0 0.2rem 0;">
    No FX conversion. Combined_Req is the sum of per-name Default_Margin_Req (IM / DMR)
    in one listing trading currency, compared with that currency’s cumulative market value
    and with each name’s signed_mv.
  </div>
</div>
""",
        unsafe_allow_html=True,
    )
    st.caption(block.note)

    if not block.by_currency:
        st.warning("No Combined Requirement to show.")
        return

    for book in block.by_currency:
        _render_currency_combined(book)


def _render_currency_combined(book: CurrencyCombinedReq) -> None:
    st.markdown(f"#### {book.trading_currency}")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Combined_Req", _fmt_num(book.combined_req, 4))
    c2.metric("GMV  Σ|signed_mv|", _fmt_num(book.gmv, 4))
    c3.metric("Combined_Req / GMV", _fmt_pct(book.combined_req_vs_gmv))
    c4.metric("NMV  Σ signed_mv", _fmt_num(book.nmv, 4))
    c5.metric("Combined_Req / NMV", _fmt_pct(book.combined_req_vs_nmv))
    for note in book.notes:
        st.caption(note)

    name_rows = []
    for name in book.names:
        name_rows.append(
            {
                "canonical_id": name.canonical_id,
                "residual_side": name.residual_side,
                "signed_mv": name.signed_mv,
                "Default_Margin_Req": name.default_margin_req,
                "IM / |signed_mv|": name.im_vs_abs_signed_mv,
                "status": name.status,
                "error": name.error,
            }
        )
    st.markdown(f"**Names in {book.trading_currency}** — IM vs that name’s signed_mv")
    st.caption("Percentage = Default_Margin_Req / |signed_mv| (shorts stay non-negative). signed_mv keeps its sign.")
    st.dataframe(
        pd.DataFrame(name_rows),
        width="stretch",
        hide_index=True,
        column_config={
            "signed_mv": st.column_config.NumberColumn("signed_mv", format="%.4f"),
            "Default_Margin_Req": st.column_config.NumberColumn("Default_Margin_Req (IM / DMR)", format="%.4f"),
            "IM / |signed_mv|": st.column_config.NumberColumn("IM / |signed_mv|", format="%.2%"),
        },
    )


def _load_step1_from_session_or_prompt():
    """Return (portfolio, source_label). Never fetches market data."""
    result = st.session_state.get("last_result")
    if result is not None:
        snap = st.session_state.get("last_snapshot_dir")
        asof = result.requested_as_of.isoformat()
        label = f"In-session step-1 result (requested as-of {asof}"
        if snap:
            label += f"; snapshot `{snap}`"
        label += "). Rule applied in memory — no market-data refetch."
        return result, label

    st.warning(
        "No step-1 result is in this session yet. "
        "Open the **Portfolio** page, click **Fetch and compute**, then come back here. "
        "This page does not re-fetch market data just to apply a rule."
    )
    runs = list_snapshots()
    if not runs:
        st.info(f"No saved snapshots were found under `{OUTPUTS_DIR}`.")
        return None, None

    latest = latest_snapshot()
    options = [str(p) for p in runs]
    default_ix = 0 if latest is None else options.index(str(latest))
    st.markdown("Or load a previously saved snapshot (step-1 JSON only; the rule is re-applied in memory):")
    chosen = st.selectbox("Saved snapshot", options, index=default_ix)
    if st.button("Load snapshot", type="primary"):
        portfolio, _saved_m1 = load_snapshot(chosen)
        st.session_state["last_result"] = portfolio
        st.session_state["last_snapshot_dir"] = chosen
        # Drop a stale in-session M1 so the chosen method is applied fresh from step-1.
        st.session_state.pop("last_m1", None)
        st.session_state["last_m1_method"] = None
        st.session_state.pop("last_method_result", None)
        st.session_state["last_method_label"] = None
        st.rerun()
    return None, None


def render_methods() -> None:
    st.title("Methods")
    st.caption(
        "Step 2 · apply a margin method to the step-1 book already fetched (or to a saved snapshot). "
        "Market data is not fetched on this page."
    )

    method = st.selectbox(
        "Method",
        METHOD_OPTIONS,
        index=0,
        help="Choose one method to inspect in detail. Open the Compare page to see Combined_Req for every method.",
    )

    portfolio, source_label = _load_step1_from_session_or_prompt()
    if portfolio is None:
        return

    st.info(source_label)

    cached_method = st.session_state.get("last_method_label")
    result = st.session_state.get("last_method_result")
    if result is None or cached_method != method:
        result = _apply_selected(method, portfolio)
        st.session_state["last_method_result"] = result
        st.session_state["last_method_label"] = method
        if method == "M1_GS_1806":
            st.session_state["last_m1"] = result
            st.session_state["last_m1_method"] = method

    if method == "M1_GS_1806":
        _render_m1(portfolio, result)
        return
    if method == "M2_CITI_19":
        _render_m2(portfolio, result)
        return
    st.error(f"{method} is listed but not implemented yet.")
    return



def _render_m1(portfolio, m1) -> None:
    st.subheader("M1_GS_1806 results")
    st.caption(
        "Per-name IM = Default_Margin_Req = MDR × Market_Value + LiquidityReq. "
        "Market_Value is |net shares| × used-as-of unadjusted close in the listing currency. "
        "Lots of the same name are netted first; the MDR rate follows the residual side. "
        "L_days uses step-1 ADV60 and equals S_Lq_Days60. No FX conversion."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m1)
    st.download_button(
        "Download Excel (step-1 metrics + M1 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M1 run"):
        run_dir = save_snapshot(portfolio, m1)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    name_cols = [
        "canonical_id", "market_label", "market_class", "trading_currency",
        "residual_side", "abs_net_shares", "used_as_of", "close", "market_value",
        "adv60", "l_days", "s_lq_days60", "mdr_rate", "mdr_amount",
        "lr_lt_1", "lr_lt_5", "lr_lt_10", "lr_lt_30", "lr_gt_30", "lr_ttl",
        "im", "im_pct_of_mv", "status", "error",
    ]
    names = pd.DataFrame([x.to_dict() for x in m1.names])
    if not names.empty:
        rename = {
            "l_days": "L_days", "s_lq_days60": "S_Lq_Days60",
            "market_value": "Market_Value", "mdr_rate": "MDR_rate",
            "mdr_amount": "MDR_amount",
            "lr_lt_1": "LR_<1", "lr_lt_5": "LR_<5", "lr_lt_10": "LR_<10",
            "lr_lt_30": "LR_<30", "lr_gt_30": "LR_>30", "lr_ttl": "LR_ttl",
            "im": "Default_Margin_Req", "im_pct_of_mv": "IM_pct_of_MV",
        }
        st.dataframe(
            names[[c for c in name_cols if c in names.columns]].rename(columns=rename),
            width="stretch",
            hide_index=True,
        )

    st.subheader("M1 IM totals by trading currency")
    st.caption(m1.cross_currency_note)
    ccy_rows = []
    for ccy, tot in m1.by_currency.items():
        ccy_rows.append(
            {
                "trading_currency": ccy,
                "n_names": tot.n_names,
                "n_ok": tot.n_ok,
                "n_error": tot.n_error,
                "Market_Value_total": tot.market_value_total,
                "MDR_total": tot.mdr_total,
                "LR_ttl_total": tot.lr_ttl_total,
                "Default_Margin_Req": tot.im_total,
                "notes": " | ".join(tot.notes or []),
            }
        )
    if ccy_rows:
        st.dataframe(pd.DataFrame(ccy_rows), width="stretch", hide_index=True)

    err_names = [x for x in m1.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM (for example missing ADV60). See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    # Directly below the currency IM totals, as requested.
    combined = build_combined_req(portfolio, m1)
    _render_combined_req(combined)

    with st.expander("M1_GS_1806 parameters used", expanded=False):
        params = m1_parameters_used()
        st.markdown(
            f"""
- **Method:** {params['method_title']} (dropdown label: M1_GS_1806)
- **Rule file:** `{params['rule_spec']}`
- **IM:** {params['im_definition']}
- **L_days:** {params['l_days_adv_convention']}
- **Netting:** {params['netting_rule']}
- **Currency:** {params['currency_rule']}
- **USA:** CoreMarket, long MDR 25%, short MDR 20%
- **HK:** CoreMarket, long MDR 30%, short MDR 30%
- **A-share:** NewMarket, long MDR 35%, short MDR 35%
"""
        )
        st.caption("Edit rates and layer coefficients in src/rule_match/method_1_gs_1806/config.py.")
        st.json({"markets": params["markets"], "schedules": params["schedules"]})

    m1_notes = []
    for row in m1.names:
        m1_notes.extend(row.notes or [])
    for tot in m1.by_currency.values():
        m1_notes.extend(tot.notes or [])
    if m1_notes:
        with st.expander("M1 notes"):
            for note in dict.fromkeys(m1_notes):
                st.write(f"- {note}")


def _render_m2(portfolio, m2) -> None:
    """Detailed packaged-base and add-on composition for Method 2. No FX note."""
    st.subheader("M2_CITI_19 results")
    st.caption(
        "Packaged same-currency base, then add-ons on residual notional "
        "V_i × (1 − base_rate). Currency Combined_Req is the sum of name IMs. "
        "US/HK are developed; A-share is emerging. This classification is Method 2 only."
    )

    asof = portfolio.requested_as_of.isoformat()
    xlsx = excel_bytes(portfolio, m2=m2)
    st.download_button(
        "Download Excel (step-1 metrics + M2 breakdown + Combined_Req)",
        data=xlsx,
        file_name=f"IM_output_M2_asof_{asof}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    if st.button("Save snapshot with this M2 run"):
        run_dir = save_snapshot(portfolio, m2=m2)
        st.session_state["last_snapshot_dir"] = str(run_dir)
        st.success(f"Snapshot written to `{run_dir}`.")

    currencies = present_currencies(m2.currencies or list(m2.by_currency))
    for ccy in currencies:
        tot = m2.by_currency[ccy]
        st.markdown(f"### {ccy}")
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Combined_Req", _fmt_num(tot.combined_req, 4))
        g2.metric("GMV", _fmt_num(tot.gmv, 4))
        g3.metric("Combined_Req / GMV", _fmt_pct(tot.combined_req_vs_gmv))
        g4.metric("base_rate", _fmt_pct(tot.base_rate))

        st.markdown("**Packaged base sources**")
        binding = tot.m_raw_max
        def _mark(value, label):
            if value is None or binding is None:
                return label
            return f"{label}  ← max" if abs(value - binding) <= 1e-9 else label
        src_rows = [
            {
                "item": _mark(tot.m_market, "M_market (worst-case drawdown)"),
                "amount": tot.m_market,
                "note": (
                    f"{tot.market_group}: shock {tot.shock_rate:.2%}, "
                    f"Gains Factor {tot.gains_factor:.0%}; "
                    f"B={_fmt_num(tot.long_notional, 4)}, S={_fmt_num(tot.short_notional, 4)}"
                ),
            },
            {
                "item": _mark(tot.m_min, "M_min (minimum margin)"),
                "amount": tot.m_min,
                "note": "0.125 G developed / 0.188 G emerging",
            },
            {
                "item": _mark(tot.m_conc, "M_conc (concentration shock)"),
                "amount": tot.m_conc,
                "note": "0.50 × max V_i",
            },
            {
                "item": "max(M_market, M_min, M_conc)",
                "amount": tot.m_raw_max,
                "note": "",
            },
            {
                "item": "m(r) × that max = M_base",
                "amount": tot.m_base,
                "note": (
                    f"r={_fmt_pct(tot.r)}, m(r)={tot.m_r:g}×"
                    + ("; no usable mkt_cap, m(r)=1.0×" if tot.no_usable_mkt_cap else "")
                ),
            },
            {
                "item": "base_rate = M_base / G",
                "amount": tot.base_rate,
                "note": "each name base_i = base_rate × V_i",
            },
        ]
        st.dataframe(
            pd.DataFrame(src_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "amount": st.column_config.NumberColumn("amount", format="%.6f"),
            },
        )
        for note in tot.notes:
            st.caption(note)
        if tot.sector_baskets:
            st.markdown("**Sector baskets in this currency** (allocated to names pro-rata by |MV|)")
            st.dataframe(pd.DataFrame(tot.sector_baskets), width="stretch", hide_index=True)

        book_names = [n for n in m2.names if n.trading_currency == ccy]
        name_rows = []
        for n in book_names:
            name_rows.append(
                {
                    "canonical_id": n.canonical_id,
                    "industrial": n.industrial,
                    "sector_tag": n.sector_tag,
                    "residual_side": n.residual_side,
                    "V_i": n.v_i,
                    "residual_notional": n.residual_notional,
                    "d_i": n.d_i,
                    "HV90": n.hv90,
                    "base_i": n.base_i,
                    "A_liq": n.a_liq,
                    "A_pos": n.a_pos,
                    "A_vol": n.a_vol,
                    "A_sector": n.a_sector,
                    "IM_i": n.im,
                    "IM / V_i": n.im_pct_of_v,
                    "flags": " | ".join(n.flags or []),
                    "status": n.status,
                    "error": n.error,
                }
            )
        st.markdown(f"**Names in {ccy}** — add-ons on residual notional; IM_i = base_i + add-ons")
        st.dataframe(
            pd.DataFrame(name_rows),
            width="stretch",
            hide_index=True,
            column_config={
                "V_i": st.column_config.NumberColumn("V_i", format="%.4f"),
                "residual_notional": st.column_config.NumberColumn("residual notional", format="%.4f"),
                "d_i": st.column_config.NumberColumn("d_i (ADV90 days)", format="%.4f"),
                "HV90": st.column_config.NumberColumn("HV90", format="%.4f"),
                "base_i": st.column_config.NumberColumn("base_i", format="%.4f"),
                "A_liq": st.column_config.NumberColumn("A_liq", format="%.4f"),
                "A_pos": st.column_config.NumberColumn("A_pos", format="%.4f"),
                "A_vol": st.column_config.NumberColumn("A_vol", format="%.4f"),
                "A_sector": st.column_config.NumberColumn("A_sector (allocated)", format="%.4f"),
                "IM_i": st.column_config.NumberColumn("IM_i", format="%.4f"),
                "IM / V_i": st.column_config.NumberColumn("IM / V_i", format="%.2%"),
            },
        )
        ok_sum = sum((n.im or 0.0) for n in book_names if n.status == "ok" and n.im is not None)
        if tot.combined_req is not None and abs(ok_sum - tot.combined_req) > 1e-6:
            st.error(
                f"{ccy}: name IM sum {_fmt_num(ok_sum)} does not equal Combined_Req {_fmt_num(tot.combined_req)}."
            )
        else:
            st.caption(f"{ccy} Combined_Req equals the sum of name IMs ({_fmt_num(ok_sum, 4)}).")

    err_names = [x for x in m2.names if x.status == "error"]
    if err_names:
        st.warning("Some names have no IM (for example a missing signed_mv). See the error column.")
        st.table(pd.DataFrame([{"canonical_id": x.canonical_id, "error": x.error} for x in err_names]))

    with st.expander("M2_CITI_19 parameters used", expanded=False):
        params = m2_parameters_used()
        st.markdown(
            f"""
- **Method:** {params['method_title']} (dropdown label: M2_CITI_19)
- **Rule file:** `{params['rule_spec']}`
- **Netting:** {params['netting_rule']}
- **Add-ons:** {params['addon_notional_rule']}
- **Industry:** {params['industrial_rule']}
- **Currency:** {params['currency_rule']}
"""
        )
        st.caption("Edit rates in src/rule_match/method_2_citi_19/config.py.")
        st.json({k: params[k] for k in params if k not in {"currency_rule", "netting_rule", "addon_notional_rule", "industrial_rule"}})

    m2_notes = []
    for row in m2.names:
        m2_notes.extend(row.notes or [])
        m2_notes.extend(row.flags or [])
    for tot in m2.by_currency.values():
        m2_notes.extend(tot.notes or [])
    if m2_notes:
        with st.expander("M2 notes and flags"):
            for note in dict.fromkeys(m2_notes):
                st.write(f"- {note}")




def render() -> None:
    render_methods()


def main() -> None:
    render_methods()


if __name__ == "__main__":
    main()
