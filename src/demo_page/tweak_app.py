"""Step 4 · Qty and Step 5 · Weight: local position tweaks, no market-data refetch."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from demo_page.compare_cards import render_method_cards
from demo_page.session_book import book_fingerprint, current_portfolio, render_missing_book_prompt
from get_portfolio.rebuild import rebuild_portfolio_from_quantities, _usable_close
from get_portfolio.tweak import (
    QTY_STEP,
    apply_qty_step,
    apply_weight_step,
    clamp_weight,
    currency_sleeves,
    initial_qty_from_book,
    remap_values,
    rebuild_from_weights,
    zeros_for_book,
)
from rule_match.method_2_citi_19.engine import present_currencies

# Isolated session keys: visiting one page must not overwrite the other.
QTY_SHARES = "tweak_qty_shares"
QTY_FINGERPRINT = "tweak_qty_fingerprint"
QTY_EDITOR_NONCE = "tweak_qty_editor_nonce"

WGT_WEIGHTS = "tweak_wgt_weights"
WGT_NAV = "tweak_wgt_nav"
WGT_FINGERPRINT = "tweak_wgt_fingerprint"
WGT_EDITOR_NONCE = "tweak_wgt_editor_nonce"
WGT_CLAMP_NOTE = "tweak_wgt_clamp_note"


def _ticker_label(portfolio, canonical_id: str) -> str:
    for lot in portfolio.lots or []:
        if lot.canonical_id == canonical_id and lot.input_ticker:
            return lot.input_ticker
    return canonical_id


def _fmt_shares(value: float | None) -> str:
    if value is None:
        return "—"
    try:
        q = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(q - round(q)) < 1e-9:
        return f"{int(round(q)):,}"
    text = f"{q:,.6f}".rstrip("0").rstrip(".")
    return text


def _mv_flag(close) -> str:
    if _usable_close(close) is None:
        if close is None:
            return "missing close — MV / IM skipped"
        return "close is 0 — MV / IM skipped"
    return ""


def _ensure_qty_state(portfolio) -> None:
    fp = book_fingerprint(portfolio)
    prev_fp = st.session_state.get(QTY_FINGERPRINT)
    if prev_fp == fp and isinstance(st.session_state.get(QTY_SHARES), dict):
        return
    prev = st.session_state.get(QTY_SHARES) or {}
    first_init = initial_qty_from_book(portfolio) if prev_fp is None and not prev else None
    ids = [u.canonical_id for u in portfolio.underlyings]
    st.session_state[QTY_SHARES] = remap_values(prev, ids, first_init=first_init)
    st.session_state[QTY_FINGERPRINT] = fp
    st.session_state[QTY_EDITOR_NONCE] = int(st.session_state.get(QTY_EDITOR_NONCE) or 0) + 1


def _ensure_weight_state(portfolio) -> None:
    fp = book_fingerprint(portfolio)
    prev_fp = st.session_state.get(WGT_FINGERPRINT)
    currencies = present_currencies(u.trading_currency for u in portfolio.underlyings)
    if prev_fp == fp and isinstance(st.session_state.get(WGT_WEIGHTS), dict):
        nav = st.session_state.setdefault(WGT_NAV, {})
        for ccy in currencies:
            nav.setdefault(ccy, 0.0)
        return
    prev_w = st.session_state.get(WGT_WEIGHTS) or {}
    # First visit and remaps both start missing names at 0; never import qty / Step-1 size.
    ids = [u.canonical_id for u in portfolio.underlyings]
    first_init = zeros_for_book(portfolio) if prev_fp is None and not prev_w else None
    st.session_state[WGT_WEIGHTS] = remap_values(prev_w, ids, first_init=first_init)
    prev_nav = st.session_state.get(WGT_NAV) or {}
    st.session_state[WGT_NAV] = {ccy: float(prev_nav[ccy]) if ccy in prev_nav else 0.0 for ccy in currencies}
    st.session_state[WGT_FINGERPRINT] = fp
    st.session_state[WGT_EDITOR_NONCE] = int(st.session_state.get(WGT_EDITOR_NONCE) or 0) + 1
    # Refresh number_input widget keys for currencies that appeared after a remap.
    for ccy in currencies:
        nav_key = f"tweak_wgt_nav_input_{ccy}"
        if nav_key not in st.session_state:
            st.session_state[nav_key] = float(st.session_state[WGT_NAV].get(ccy) or 0.0)


def _qty_table(portfolio, shares: dict[str, float]) -> pd.DataFrame:
    rows = []
    for u in portfolio.underlyings:
        qty = float(shares.get(u.canonical_id, 0.0))
        close = u.close
        usable = _usable_close(close)
        mv = (qty * usable) if usable is not None else None
        rows.append(
            {
                "canonical_id": u.canonical_id,
                "ticker": _ticker_label(portfolio, u.canonical_id),
                "trading_currency": u.trading_currency,
                "close": close,
                "signed_qty": qty,
                "signed_mv": mv,
                "flag": _mv_flag(close),
            }
        )
    return pd.DataFrame(rows)


def _weight_table(portfolio, weights: dict[str, float], nav_by_ccy: dict[str, float]) -> pd.DataFrame:
    from get_portfolio.tweak import weights_to_signed_shares

    shares = weights_to_signed_shares(portfolio, weights, nav_by_ccy)
    rows = []
    for u in portfolio.underlyings:
        w, _ = clamp_weight(weights.get(u.canonical_id, 0.0))
        close = u.close
        usable = _usable_close(close)
        qty = shares.get(u.canonical_id, 0.0)
        # If close is unusable, do not display a fabricated qty.
        show_qty = None if usable is None else qty
        mv = (qty * usable) if usable is not None else None
        rows.append(
            {
                "canonical_id": u.canonical_id,
                "ticker": _ticker_label(portfolio, u.canonical_id),
                "trading_currency": u.trading_currency,
                "close": close,
                "weight_pct": w * 100.0,
                "implied_qty": show_qty,
                "signed_mv": mv,
                "flag": _mv_flag(close),
            }
        )
    return pd.DataFrame(rows)


def _sync_qty_from_editor(edited: pd.DataFrame) -> None:
    shares = dict(st.session_state[QTY_SHARES])
    changed = False
    for rec in edited.to_dict(orient="records"):
        cid = rec["canonical_id"]
        try:
            qty = float(rec["signed_qty"])
        except (TypeError, ValueError):
            continue
        if shares.get(cid) != qty:
            shares[cid] = qty
            changed = True
    if changed:
        st.session_state[QTY_SHARES] = shares


def _sync_weight_from_editor(edited: pd.DataFrame) -> None:
    weights = dict(st.session_state[WGT_WEIGHTS])
    notes: list[str] = []
    changed = False
    for rec in edited.to_dict(orient="records"):
        cid = rec["canonical_id"]
        try:
            pct = float(rec["weight_pct"])
        except (TypeError, ValueError):
            continue
        w, clamped = clamp_weight(pct / 100.0)
        if clamped:
            notes.append(f"{cid}: weight clamped to [-100%, 100%].")
        if weights.get(cid) != w:
            weights[cid] = w
            changed = True
    if changed:
        st.session_state[WGT_WEIGHTS] = weights
    if notes:
        st.session_state[WGT_CLAMP_NOTE] = " ".join(dict.fromkeys(notes))
        # Re-key the editor so the cell shows the clamped bound.
        st.session_state[WGT_EDITOR_NONCE] = int(st.session_state.get(WGT_EDITOR_NONCE) or 0) + 1
        st.rerun()


def _bump(nonce_key: str) -> None:
    st.session_state[nonce_key] = int(st.session_state.get(nonce_key) or 0) + 1


def _render_locked_caption(portfolio, mode: str) -> None:
    asof = portfolio.requested_as_of.isoformat()
    snap = st.session_state.get("last_snapshot_dir")
    extra = f"; snapshot `{snap}`" if snap else ""
    st.info(
        f"Locked step-1 book (requested as-of {asof}{extra}). "
        f"{mode} tweaks are computed locally; market data is not re-fetched. "
        "Combined_Req / GMV uses securities GMV (Σ|signed MV|). Cash is not in IM or the denominator."
    )


def _render_cards(rebuilt, currencies: list[str]) -> None:
    if not currencies:
        st.warning("No listing currency is ready for IM on this page.")
        return
    render_method_cards(rebuilt, currencies=currencies)


def render_qty() -> None:
    st.title("Qty")
    st.caption(
        "Step 4 · quantity tweak workspace. Long/short is the sign of signed shares. "
        "Edit a cell (step 100) or select a name and use the buttons (±100). "
        "This page does not use weights or a cash sleeve, and it does not share state with Step 5."
    )
    portfolio = current_portfolio()
    if portfolio is None:
        render_missing_book_prompt(widget_key="tweak_qty_snapshot")
        return
    _ensure_qty_state(portfolio)
    _render_locked_caption(portfolio, "Qty")

    shares = st.session_state[QTY_SHARES]
    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.subheader("Positions")
        df = _qty_table(portfolio, shares)
        nonce = int(st.session_state.get(QTY_EDITOR_NONCE) or 0)
        edited = st.data_editor(
            df,
            width="stretch",
            hide_index=True,
            num_rows="fixed",
            disabled=["canonical_id", "ticker", "trading_currency", "close", "signed_mv", "flag"],
            column_order=["ticker", "trading_currency", "close", "signed_qty", "signed_mv", "flag"],
            column_config={
                "canonical_id": st.column_config.TextColumn("canonical_id"),
                "ticker": st.column_config.TextColumn("Ticker"),
                "trading_currency": st.column_config.TextColumn("Currency"),
                "close": st.column_config.NumberColumn("Close", format="%.4f"),
                "signed_qty": st.column_config.NumberColumn(
                    "Signed qty",
                    step=int(QTY_STEP),
                    help="Positive = long, negative = short. Type any number; buttons add ±100.",
                    required=True,
                ),
                "signed_mv": st.column_config.NumberColumn("Signed MV", format="%.2f"),
                "flag": st.column_config.TextColumn("Flag"),
            },
            key=f"tweak_qty_editor_{nonce}",
        )
        _sync_qty_from_editor(edited)

        ids = list(df["canonical_id"])
        labels = {row.canonical_id: f"{row.ticker} ({row.trading_currency})" for row in df.itertuples()}
        btn_row = st.columns([3, 1, 1])
        with btn_row[0]:
            selected = st.selectbox(
                "Selected name",
                options=ids,
                index=None,
                format_func=lambda cid: labels.get(cid, cid),
                placeholder="Select a row first",
                key="tweak_qty_selected",
            )
        with btn_row[1]:
            up = st.button("▲ +100", width="stretch", key="tweak_qty_up")
        with btn_row[2]:
            down = st.button("▼ −100", width="stretch", key="tweak_qty_down")
        if up or down:
            if not selected:
                st.warning("Select a row first.")
            else:
                cur = float(st.session_state[QTY_SHARES].get(selected, 0.0))
                st.session_state[QTY_SHARES][selected] = apply_qty_step(cur, 1 if up else -1)
                _bump(QTY_EDITOR_NONCE)
                st.rerun()

    rebuilt = rebuild_portfolio_from_quantities(portfolio, st.session_state[QTY_SHARES])
    currencies = present_currencies(rebuilt.currencies or [])
    with right:
        st.subheader("Combined_Req / GMV")
        _render_cards(rebuilt, currencies)


def render_weight() -> None:
    st.title("Weight")
    st.caption(
        "Step 5 · weight tweak workspace. Each listing currency has its own NAV. "
        "w_i is in [−100%, +100%]; long/short is the sign. "
        "Cash is the accounting residual w_cash = 1 − w_long + w_short and is not included in IM. "
        "This page does not import Step-1 or Step-4 quantities, and it does not share state with Step 4."
    )
    portfolio = current_portfolio()
    if portfolio is None:
        render_missing_book_prompt(widget_key="tweak_wgt_snapshot")
        return
    _ensure_weight_state(portfolio)
    _render_locked_caption(portfolio, "Weight")

    currencies_all = present_currencies(u.trading_currency for u in portfolio.underlyings)
    st.markdown("**NAV by listing currency** (required to compute implied shares and IM).")
    nav_cols = st.columns(max(1, len(currencies_all)))
    for col, ccy in zip(nav_cols, currencies_all):
        with col:
            nav_key = f"tweak_wgt_nav_input_{ccy}"
            if nav_key not in st.session_state:
                st.session_state[nav_key] = float(st.session_state[WGT_NAV].get(ccy) or 0.0)
            value = st.number_input(
                f"{ccy} NAV",
                min_value=0.0,
                step=1000.0,
                format="%.2f",
                key=nav_key,
                help="Per-currency NAV. Leave at 0 until you are ready to run IM in this currency.",
            )
            st.session_state[WGT_NAV][ccy] = float(value)

    sleeves = currency_sleeves(portfolio, st.session_state[WGT_WEIGHTS], st.session_state[WGT_NAV])
    missing_nav = [ccy for ccy in currencies_all if not sleeves[ccy].nav_valid]
    if missing_nav:
        st.warning(
            "Enter a NAV greater than 0 for "
            + ", ".join(missing_nav)
            + " before IM can be run in that currency. Other currencies with a valid NAV still run."
        )

    sleeve_rows = []
    for ccy in currencies_all:
        s = sleeves[ccy]
        sleeve_rows.append(
            {
                "currency": ccy,
                "NAV": s.nav,
                "w_long": s.w_long,
                "w_short": s.w_short,
                "w_cash": s.w_cash,
                "cash_amount": s.cash_amount,
            }
        )
    st.dataframe(
        pd.DataFrame(sleeve_rows),
        width="stretch",
        hide_index=True,
        column_config={
            "NAV": st.column_config.NumberColumn("NAV", format="%.2f"),
            "w_long": st.column_config.NumberColumn("w_long", format="%.4f"),
            "w_short": st.column_config.NumberColumn("w_short", format="%.4f"),
            "w_cash": st.column_config.NumberColumn("w_cash", format="%.4f"),
            "cash_amount": st.column_config.NumberColumn("Cash amount", format="%.2f"),
        },
    )

    note = st.session_state.pop(WGT_CLAMP_NOTE, None)
    if note:
        st.info(note)

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.subheader("Positions")
        df = _weight_table(portfolio, st.session_state[WGT_WEIGHTS], st.session_state[WGT_NAV])
        # Display-only implied qty as a formatted string so we do not suggest share rounding.
        display = df.copy()
        display["implied_qty"] = [_fmt_shares(q) for q in df["implied_qty"]]
        nonce = int(st.session_state.get(WGT_EDITOR_NONCE) or 0)
        edited = st.data_editor(
            display,
            width="stretch",
            hide_index=True,
            num_rows="fixed",
            disabled=[
                "canonical_id",
                "ticker",
                "trading_currency",
                "close",
                "implied_qty",
                "signed_mv",
                "flag",
            ],
            column_order=[
                "ticker",
                "trading_currency",
                "close",
                "weight_pct",
                "implied_qty",
                "signed_mv",
                "flag",
            ],
            column_config={
                "canonical_id": st.column_config.TextColumn("canonical_id"),
                "ticker": st.column_config.TextColumn("Ticker"),
                "trading_currency": st.column_config.TextColumn("Currency"),
                "close": st.column_config.NumberColumn("Close", format="%.4f"),
                "weight_pct": st.column_config.NumberColumn(
                    "Weight %",
                    step=1,
                    min_value=-100,
                    max_value=100,
                    help="Signed weight in percent, in [−100, 100]. Buttons add ±1 percentage point.",
                    required=True,
                ),
                "implied_qty": st.column_config.TextColumn(
                    "Implied qty",
                    help="Q_i = w_i × NAV / close, full precision internally.",
                ),
                "signed_mv": st.column_config.NumberColumn("Signed MV", format="%.2f"),
                "flag": st.column_config.TextColumn("Flag"),
            },
            key=f"tweak_wgt_editor_{nonce}",
        )
        _sync_weight_from_editor(edited)

        ids = list(df["canonical_id"])
        labels = {row.canonical_id: f"{row.ticker} ({row.trading_currency})" for row in df.itertuples()}
        btn_row = st.columns([3, 1, 1])
        with btn_row[0]:
            selected = st.selectbox(
                "Selected name",
                options=ids,
                index=None,
                format_func=lambda cid: labels.get(cid, cid),
                placeholder="Select a row first",
                key="tweak_wgt_selected",
            )
        with btn_row[1]:
            up = st.button("▲ +1%", width="stretch", key="tweak_wgt_up")
        with btn_row[2]:
            down = st.button("▼ −1%", width="stretch", key="tweak_wgt_down")
        if up or down:
            if not selected:
                st.warning("Select a row first.")
            else:
                cur = float(st.session_state[WGT_WEIGHTS].get(selected, 0.0))
                new, clamped = apply_weight_step(cur, 1 if up else -1)
                st.session_state[WGT_WEIGHTS][selected] = new
                if clamped:
                    st.session_state[WGT_CLAMP_NOTE] = (
                        f"{selected}: weight clamped to [−100%, 100%]."
                    )
                _bump(WGT_EDITOR_NONCE)
                st.rerun()

    rebuilt = rebuild_from_weights(
        portfolio, st.session_state[WGT_WEIGHTS], st.session_state[WGT_NAV]
    )
    valid_ccy = [ccy for ccy in currencies_all if sleeves[ccy].nav_valid]
    with right:
        st.subheader("Combined_Req / GMV")
        _render_cards(rebuilt, valid_ccy)
