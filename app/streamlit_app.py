"""Pistachio market explorer: live views of the serving tables for research questions Q1-Q4.

    streamlit run app/streamlit_app.py

Reads PostgreSQL through psql using the PG* environment variables (see README).
"""

import streamlit as st

import db

st.set_page_config(page_title="Pistachio Market Explorer", page_icon="🌰", layout="wide")

pages = {
    "Overview": [st.Page("views/overview.py", title="Overview", default=True)],
    "Research questions": [
        st.Page("views/supply.py", title="Q1 · Supply"),
        st.Page("views/demand.py", title="Q2 · Demand & trade"),
        st.Page("views/prices.py", title="Q3 · Markets & prices"),
        st.Page("views/prediction.py", title="Q4 · Price prediction"),
    ],
    "Outputs": [
        st.Page("views/reports.py", title="Live reports"),
        st.Page("views/pipeline.py", title="Pipeline status"),
    ],
}
page = st.navigation(pages)

with st.sidebar:
    st.caption(f"Database: `{db.connection_label()}`")
    if "loaded_at" not in st.session_state:
        st.session_state.loaded_at = db.loaded_at()
    st.caption(f"Data as of {st.session_state.loaded_at} · cached {db.CACHE_SECONDS // 60} min")
    if st.button("Refresh data", width="stretch"):
        st.cache_data.clear()
        st.session_state.loaded_at = db.loaded_at()
        st.rerun()
    try:
        missing = db.missing_serving_tables()
    except db.DatabaseError as error:
        st.error(f"Cannot reach the database.\n\n{error}")
        st.stop()
    if missing:
        st.warning(
            "Not yet published on the server, built live for this view: "
            + ", ".join(f"`{t}`" for t in missing)
            + ". Publish with `python -m src.pipeline --stages serving checks`.")

page.run()
