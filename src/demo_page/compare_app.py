"""Step 3 · Compare: Combined_Req and Combined_Req/GMV for every implemented method."""

from __future__ import annotations

import streamlit as st

from demo_page.compare_cards import render_method_cards
from demo_page.session_book import current_portfolio, render_missing_book_prompt


def render_compare() -> None:
    st.title("Compare")
    st.caption(
        "Step 3 · run every implemented method on the same Step-1 book. "
        "Only Combined_Req and Combined_Req / GMV are shown, by listing currency. "
        "Market data is not fetched on this page."
    )

    portfolio = current_portfolio()
    if portfolio is None:
        render_missing_book_prompt(widget_key="compare_snapshot")
        return

    asof = portfolio.requested_as_of.isoformat()
    snap = st.session_state.get("last_snapshot_dir")
    label = f"In-session step-1 result (requested as-of {asof}"
    if snap:
        label += f"; snapshot `{snap}`"
    label += "). Each method is applied independently in memory."
    st.info(label)

    render_method_cards(portfolio)


def render() -> None:
    render_compare()
