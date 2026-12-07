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
    "Outputs": [
        st.Page("views/reports.py", title="Live reports"),
        st.Page("views/data_explorer.py", title="Data explorer"),
    ],
}
page = st.navigation(pages)

startup_error = ""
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
        startup_error = f"Cannot reach the database.\n\n{error}"
    else:
        if missing:
            startup_error = ("Serving tables not built: " + ", ".join(f"`{t}`" for t in missing)
                             + ". Build them with `python -m src.pipeline --stages serving checks`.")
    if startup_error:
        st.error("The app needs setup before it can load. See the main page for details.")

# A fatal error must never live only in the sidebar. Streamlit collapses the sidebar on narrow
# windows and some browsers restore that collapsed state, which otherwise leaves a blank main page.
if startup_error:
    st.title("Pistachio Market Explorer")
    st.error(startup_error)
    st.info("Run `scripts/setup_db.sh` once, then reload this page.")
    st.stop()

page.run()
