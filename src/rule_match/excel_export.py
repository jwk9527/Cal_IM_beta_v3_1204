"""Excel workbook with step-1 metrics and Method_1_GS_1806 breakdown."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from get_portfolio.models import PortfolioResult
from rule_match.combined_req import SECTION_TITLE, build_combined_req, currency_rows, name_rows
from rule_match.models import M1Result
from rule_match.method_2_citi_19.models import M2Result

LOT_COLS = [
    "lot_id", "input_ticker", "canonical_id", "market", "exchange", "exchange_region",
    "trading_currency", "side", "quantity", "signed_shares", "industrial",
    "requested_as_of", "used_as_of", "close", "signed_mv",
    "adv20", "adv60", "adv90", "adv20_error", "adv60_error", "adv90_error",
    "vol20", "vol60", "hv90", "hv90_error", "s_lq_days20", "s_lq_days60", "s_lq_days90", "s_ownership",
    "price_source", "vol_source", "hist_source", "status", "error",
]

UNDERLYING_COLS = [
    "canonical_id", "market", "exchange", "exchange_region", "trading_currency", "industrial",
    "lot_count", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv",
    "adv20", "adv60", "adv90", "adv20_error", "adv60_error", "adv90_error",
    "vol20", "vol60", "hv90", "hv90_error", "vol_price_adjust",
    "s_lq_days20", "s_lq_days60", "s_lq_days90", "s_ownership",
    "shares_outstanding", "shares_outstanding_as_of",
    "shares_outstanding_is_historical", "shares_outstanding_source",
    "mkt_cap", "mkt_cap_currency", "mkt_cap_as_of",
    "mkt_cap_is_historical", "mkt_cap_source", "mkt_cap_error",
    "price_source", "vol_source", "status", "error",
]

M1_NAME_COLS = [
    "canonical_id", "market", "market_label", "market_class", "exchange_region",
    "trading_currency", "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "market_value", "adv60",
    "l_days", "s_lq_days60",
    "mdr_rate", "mdr_amount",
    "lr_lt_1", "lr_lt_5", "lr_lt_10", "lr_lt_30", "lr_gt_30", "lr_ttl",
    "im", "im_pct_of_mv", "status", "error",
]

M1_NAME_HEADERS = {
    "l_days": "L_days",
    "s_lq_days60": "S_Lq_Days60",
    "market_value": "Market_Value",
    "mdr_rate": "MDR_rate",
    "mdr_amount": "MDR_amount",
    "lr_lt_1": "LR_<1",
    "lr_lt_5": "LR_<5",
    "lr_lt_10": "LR_<10",
    "lr_lt_30": "LR_<30",
    "lr_gt_30": "LR_>30",
    "lr_ttl": "LR_ttl",
    "im": "Default_Margin_Req",
    "im_pct_of_mv": "IM_pct_of_MV",
}


def _frame(rows: list[dict[str, Any]], columns: list[str]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=columns)
    keep = [c for c in columns if c in df.columns]
    extra = [c for c in df.columns if c not in keep and c != "notes"]
    return df[keep + extra]


def _notes_frame(portfolio: PortfolioResult, m1: M1Result | None, m2: "M2Result | None" = None) -> pd.DataFrame:
    rows: list[dict[str, str]] = []
    if portfolio.cross_currency_note:
        rows.append({"scope": "portfolio", "id": "", "note": portfolio.cross_currency_note})
    for lot in portfolio.lots:
        for note in lot.notes or []:
            rows.append({"scope": "lot", "id": lot.lot_id, "note": note})
    for u in portfolio.underlyings:
        for note in u.notes or []:
            rows.append({"scope": "underlying", "id": u.canonical_id, "note": note})
        for book in portfolio.by_currency.values():
            pass
    for ccy, book in portfolio.by_currency.items():
        for note in book.notes or []:
            rows.append({"scope": "portfolio_currency", "id": ccy, "note": note})
    if m1 is not None:
        if m1.cross_currency_note:
            rows.append({"scope": "M1", "id": m1.method_id, "note": m1.cross_currency_note})
        for name in m1.names:
            for note in name.notes or []:
                rows.append({"scope": "M1_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M1_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m1.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M1_currency", "id": ccy, "note": note})
    if m2 is not None:
        for name in m2.names:
            for note in (name.notes or []) + (name.flags or []):
                rows.append({"scope": "M2_name", "id": name.canonical_id, "note": note})
            if name.error:
                rows.append({"scope": "M2_name_error", "id": name.canonical_id, "note": name.error})
        for ccy, tot in m2.by_currency.items():
            for note in tot.notes or []:
                rows.append({"scope": "M2_currency", "id": ccy, "note": note})
    return pd.DataFrame(rows, columns=["scope", "id", "note"])


def _parameters_frame(portfolio: PortfolioResult, m1: M1Result | None, m2: "M2Result | None" = None) -> pd.DataFrame:
    rows = []
    for key, value in (portfolio.parameters or {}).items():
        if key == "formulas":
            for fname, ftext in (value or {}).items():
                rows.append({"section": "step1_formula", "key": fname, "value": ftext})
        else:
            rows.append({"section": "step1", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m1 is not None:
        params = m1.parameters or {}
        for key, value in params.items():
            if key in {"markets", "schedules"}:
                rows.append({"section": "M1", "key": key, "value": str(value)})
            else:
                rows.append({"section": "M1", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    if m2 is not None:
        for key, value in (m2.parameters or {}).items():
            rows.append({"section": "M2", "key": key, "value": value if not isinstance(value, (dict, list)) else str(value)})
    return pd.DataFrame(rows, columns=["section", "key", "value"])


def _m1_names_frame(m1: M1Result) -> pd.DataFrame:
    df = _frame([x.to_dict() for x in m1.names], M1_NAME_COLS)
    return df.rename(columns=M1_NAME_HEADERS)


def _m1_currency_frame(m1: M1Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m1.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_names", "n_ok", "n_error",
        "market_value_total", "mdr_total", "lr_ttl_total", "im_total", "notes",
    ]
    return _frame(rows, cols).rename(columns={"im_total": "Default_Margin_Req_total", "lr_ttl_total": "LR_ttl_total", "mdr_total": "MDR_total", "market_value_total": "Market_Value_total"})


def _portfolio_currency_frame(portfolio: PortfolioResult) -> pd.DataFrame:
    rows = []
    for ccy, book in portfolio.by_currency.items():
        rec = book.to_dict()
        rec["notes"] = " | ".join(book.notes or [])
        rows.append(rec)
    cols = [
        "trading_currency", "n_underlyings",
        "lmv", "smv", "gmv", "nmv",
        "p_ls_weighted_mkt_cap", "p_ls_weighted_vol",
        "p_ls_weighted_vol_20", "p_ls_weighted_vol_60",
        "p_neutrality", "notes",
    ]
    df = _frame(rows, cols)
    return df.rename(columns={
        "lmv": "LMV", "smv": "SMV", "gmv": "GMV", "nmv": "NMV",
        "p_ls_weighted_mkt_cap": "P_LS_weighted_mkt_cap",
        "p_ls_weighted_vol": "P_LS_weighted_vol",
        "p_ls_weighted_vol_20": "P_LS_weighted_vol_20",
        "p_ls_weighted_vol_60": "P_LS_weighted_vol_60",
        "p_neutrality": "P_neutrality",
    })


M2_NAME_COLS = [
    "canonical_id", "market", "trading_currency", "industrial", "sector_tag",
    "residual_side", "net_signed_shares", "abs_net_shares",
    "used_as_of", "close", "signed_mv", "v_i", "residual_notional",
    "adv90", "d_i", "hv90", "mkt_cap", "mkt_cap_currency",
    "excluded_from_r", "is_small_cap",
    "base_i", "a_liq", "a_pos", "a_vol", "a_sector",
    "im", "im_pct_of_v", "flags", "status", "error",
]


def _m2_names_frame(m2: M2Result) -> pd.DataFrame:
    rows = []
    for x in m2.names:
        rec = x.to_dict()
        rec["flags"] = " | ".join(x.flags or [])
        rows.append(rec)
    return _frame(rows, M2_NAME_COLS).rename(columns={
        "v_i": "V_i",
        "residual_notional": "residual_notional",
        "d_i": "d_i",
        "hv90": "HV90",
        "base_i": "base_i",
        "a_liq": "A_liq",
        "a_pos": "A_pos",
        "a_vol": "A_vol",
        "a_sector": "A_sector",
        "im": "IM_i",
        "im_pct_of_v": "IM_vs_V_i",
    })


def _m2_currency_frame(m2: M2Result) -> pd.DataFrame:
    rows = []
    for ccy, tot in m2.by_currency.items():
        rec = tot.to_dict()
        rec["trading_currency"] = ccy
        rec["notes"] = " | ".join(tot.notes or [])
        rec.pop("sector_baskets", None)
        rows.append(rec)
    cols = [
        "trading_currency", "market_group", "shock_rate", "gains_factor",
        "n_names", "n_ok", "n_error",
        "gmv", "long_notional", "short_notional",
        "m_market", "m_min", "m_conc", "m_raw_max",
        "r", "m_r", "no_usable_mkt_cap", "m_base", "base_rate",
        "sector_all_blank_flat_10", "combined_req", "combined_req_vs_gmv", "notes",
    ]
    return _frame(rows, cols)


def build_sheets(
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
) -> dict[str, pd.DataFrame]:
    sheets: dict[str, pd.DataFrame] = {
        "lots": _frame([x.to_dict() for x in portfolio.lots], LOT_COLS),
        "underlyings": _frame([x.to_dict() for x in portfolio.underlyings], UNDERLYING_COLS),
        "portfolio_by_currency": _portfolio_currency_frame(portfolio),
        "parameters": _parameters_frame(portfolio, m1, m2),
        "notes": _notes_frame(portfolio, m1, m2),
    }
    if m1 is not None:
        sheets["M1_per_name"] = _m1_names_frame(m1)
        sheets["M1_by_currency"] = _m1_currency_frame(m1)
        sheets["M1_parameters"] = _parameters_frame(portfolio, m1, m2).query("section == 'M1'").reset_index(drop=True)
        combined = build_combined_req(portfolio, m1)
        # Excel sheet names max 31 chars; SECTION_TITLE is 28.
        sheets[SECTION_TITLE] = pd.DataFrame(currency_rows(combined))
        sheets["Combined_Req_per_name"] = pd.DataFrame(name_rows(combined))
    if m2 is not None:
        sheets["M2_per_name"] = _m2_names_frame(m2)
        sheets["M2_by_currency"] = _m2_currency_frame(m2)
        sheets["M2_parameters"] = _parameters_frame(portfolio, m1, m2).query("section == 'M2'").reset_index(drop=True)
        m2_req_rows = []
        for ccy, tot in m2.by_currency.items():
            m2_req_rows.append(
                {
                    "trading_currency": ccy,
                    "Combined_Req": tot.combined_req,
                    "GMV": tot.gmv,
                    "Combined_Req_vs_GMV": tot.combined_req_vs_gmv,
                    "n_names": tot.n_names,
                    "n_ok": tot.n_ok,
                }
            )
        sheets["M2_Combined_Req"] = pd.DataFrame(m2_req_rows)
    return sheets


def write_excel(
    path: str | Path | BytesIO,
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
) -> Path | BytesIO:
    sheets = build_sheets(portfolio, m1, m2)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    return path


def excel_bytes(
    portfolio: PortfolioResult,
    m1: M1Result | None = None,
    m2: M2Result | None = None,
) -> bytes:
    buf = BytesIO()
    write_excel(buf, portfolio, m1, m2)
    return buf.getvalue()
