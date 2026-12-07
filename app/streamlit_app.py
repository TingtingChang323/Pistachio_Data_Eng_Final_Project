"""Pistachio market explorer: live views of the serving tables for research questions Q1-Q4.

    streamlit run app/streamlit_app.py

Reads PostgreSQL through psql using .env or the PG* environment variables (see README).
"""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repository root, for `src`

import db  # noqa: E402
import theme  # noqa: E402
from src.common.database import connection_label  # noqa: E402

st.set_page_config(page_title="Pistachio Market Explorer", page_icon="🌰", layout="wide")
theme.apply()

pages = {
    "Overview": [st.Page("views/overview.py", title="Overview", default=True)],
    "Research questions": [
        st.Page("views/q1_supply.py", title="Q1 · Supply"),
        st.Page("views/q2_demand.py", title="Q2 · Demand & trade"),
        st.Page("views/q3_prices.py", title="Q3 · Markets & prices"),
        st.Page("views/q4_prediction.py", title="Q4 · Price prediction"),
    ],
    "Outputs": [st.Page("views/reports.py", title="Live reports")],
    "Data engineering": [
        st.Page("views/architecture.py", title="Pipeline architecture"),
        st.Page("views/data_explorer.py", title="Data explorer"),
    ],
}
page = st.navigation(pages)

with st.sidebar:
    st.html(f'<div class="pst-brand"><img src="{theme.icon("pistachio")}" alt="">'
            '<span>Pistachio<br>Market Explorer</span></div>')
    st.caption(f"Database: `{connection_label()}`")
    if "loaded_at" not in st.session_state:
        st.session_state.loaded_at = db.loaded_at()
    st.caption(f"Data as of {st.session_state.loaded_at} · cached {db.CACHE_SECONDS // 60} min")
    if st.button("Refresh data", width="stretch"):
        st.cache_data.clear()
        st.session_state.loaded_at = db.loaded_at()
        st.rerun()
    try:
        missing = db.missing_serving_tables()
    except RuntimeError as error:
        st.error(f"Cannot reach the database.\n\n{error}")
        st.stop()
    if missing:
        st.error("Serving tables not built: " + ", ".join(f"`{t}`" for t in missing)
                 + ". Build them with `python -m src.pipeline --stages serving checks`.")
        st.stop()

page.run()
