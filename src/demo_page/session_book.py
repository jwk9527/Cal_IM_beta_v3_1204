"""Shared access to the locked Step-1 book (in-session or a saved snapshot)."""

from __future__ import annotations

import streamlit as st

from get_portfolio.models import PortfolioResult
from rule_match.snapshot import OUTPUTS_DIR, latest_snapshot, list_snapshots, load_snapshot


def current_portfolio() -> PortfolioResult | None:
    result = st.session_state.get("last_result")
    return result if isinstance(result, PortfolioResult) else None


def book_fingerprint(portfolio: PortfolioResult) -> tuple:
    """Identify the locked book so tweak pages can remap after a re-fetch."""
    ids = tuple(sorted(u.canonical_id for u in portfolio.underlyings))
    return (
        portfolio.requested_as_of.isoformat() if portfolio.requested_as_of else "",
        ids,
        str(st.session_state.get("last_snapshot_dir") or ""),
    )


def render_missing_book_prompt(*, widget_key: str) -> None:
    st.warning(
        "No step-1 result is in this session yet. "
        "Open the **Portfolio** page, click **Fetch and compute**, then come back here. "
        "This page does not re-fetch market data."
    )
    runs = list_snapshots()
    if not runs:
        st.info(f"No saved snapshots were found under `{OUTPUTS_DIR}`.")
        return
    latest = latest_snapshot()
    options = [str(p) for p in runs]
    default_ix = 0 if latest is None else options.index(str(latest))
    st.markdown(
        "Or load a previously saved snapshot (step-1 JSON only; methods are re-applied in memory):"
    )
    chosen = st.selectbox("Saved snapshot", options, index=default_ix, key=widget_key)
    if st.button("Load snapshot", type="primary", key=f"{widget_key}_load"):
        loaded, _saved_m1 = load_snapshot(chosen)
        st.session_state["last_result"] = loaded
        st.session_state["last_snapshot_dir"] = chosen
        st.rerun()
