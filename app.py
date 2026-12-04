"""Streamlit entry point. From the project root: streamlit run app.py

Pages (st.navigation):
  Step 1 · Portfolio  — fetch and inspect the book
  Step 2 · Methods    — detailed IM composition for one selected method
  Step 3 · Compare    — Combined_Req and Combined_Req/GMV for every method
  Step 4 · Qty        — local signed-quantity tweaks on the locked book
  Step 5 · Weight     — local NAV-weight tweaks on the locked book
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st

from demo_page.compare_app import render_compare
from demo_page.method_app import render_methods
from demo_page.portfolio_app import render
from demo_page.tweak_app import render_qty, render_weight

st.set_page_config(page_title="IM Calculator", layout="wide")

pages = {
    "Step 1": [
        st.Page(render, title="Portfolio", icon=":material/query_stats:", default=True),
    ],
    "Step 2": [
        st.Page(render_methods, title="Methods", icon=":material/calculate:"),
    ],
    "Step 3": [
        st.Page(render_compare, title="Compare", icon=":material/compare_arrows:"),
    ],
    "Step 4": [
        st.Page(render_qty, title="Qty", icon=":material/swap_vert:"),
    ],
    "Step 5": [
        st.Page(render_weight, title="Weight", icon=":material/percent:"),
    ],
}
pg = st.navigation(pages, position="sidebar")
pg.run()
