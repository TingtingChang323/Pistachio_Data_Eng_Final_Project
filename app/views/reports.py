from datetime import datetime

import pandas as pd
import streamlit as st

from src.analysis import q4_prediction as model
from src.analysis import report

st.title("Live reports")
st.caption("Every number below is recomputed from the database when the page loads or the data "
           "is refreshed. Download the report as Markdown or as a standalone HTML page.")

sections = st.multiselect("Sections", report.SECTIONS, default=report.SECTIONS)
features = None
if "Q4 · Price prediction" in sections:
    features = st.multiselect("Q4 model features", list(model.FEATURES), default=model.DEFAULT_FEATURES)

if not sections:
    st.stop()

blocks = report.build(sections, features)
markdown, page = report.to_markdown(blocks), report.to_html(blocks)
stamp = datetime.now().strftime("%Y%m%d-%H%M")
c = st.columns(2)
c[0].download_button("Download Markdown", markdown, f"pistachio-report-{stamp}.md", "text/markdown",
                     width="stretch")
c[1].download_button("Download HTML", page, f"pistachio-report-{stamp}.html", "text/html",
                     width="stretch")

with st.container(border=True):
    for kind, content in blocks:
        if kind == "h1":
            st.header(content)
        elif kind == "h2":
            st.subheader(content)
        elif kind == "p":
            st.markdown(content)
        elif kind == "li":
            st.markdown(f"- {content}")
        else:
            if not isinstance(content.index, pd.RangeIndex):
                content = content.reset_index().rename(columns={"index": ""})
            st.dataframe(content, hide_index=True, width="stretch")
