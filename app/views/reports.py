"""Live report: the four answers with their evidence, recomputed from the database, and downloadable."""

from datetime import datetime

import streamlit as st

import charts
import components
from src.analysis import q4_prediction as model
from src.analysis import report

components.page_header("Live", "Report", "Pistachio market report", "pistachio_banner")

with st.container(border=True):
    left, right = st.columns([3, 2], gap="large")
    with left:
        sections = st.multiselect("Sections", report.SECTIONS, default=report.SECTIONS)
        features = model.DEFAULT_FEATURES
        if "Q4 · Price prediction" in sections:
            features = st.multiselect("Q4 model features", list(model.FEATURES), default=model.DEFAULT_FEATURES)
    if not sections:
        st.stop()
    blocks = report.build(sections, features)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    with right:
        st.caption("Every number is recomputed from the database when the page loads or the data is refreshed.")
        st.download_button("Download HTML (with charts)", report.to_html(blocks), f"pistachio-report-{stamp}.html",
                           "text/html", type="primary", width="stretch")
        st.download_button("Download Markdown", report.to_markdown(blocks), f"pistachio-report-{stamp}.md",
                           "text/markdown", width="stretch")

items: list[str] = []
for kind, content in [*blocks, ("end", None)]:
    if kind != "li" and items:
        components.bullet_list(items)
        items = []
    if kind == "li":
        items.append(content)
    elif kind == "p":
        st.markdown(content)
    elif kind == "h2":
        components.section(content)
    elif kind == "h3":
        st.markdown(f"**{content}**")
    elif kind == "answer":
        components.answer_card(content)
    elif kind == "kpis":
        components.kpi_row(content)
    elif kind == "chart":
        charts.show(content)
    elif kind == "table":
        components.styled_table(*content)
    elif kind == "insights":
        components.key_insights(*content)
