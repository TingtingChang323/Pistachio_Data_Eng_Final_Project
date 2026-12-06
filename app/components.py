"""Page sections shared by the Q1-Q4 views."""

from collections.abc import Iterable

import streamlit as st

from src.analysis.summary import Summary


def bullet_list(lines: Iterable[str]) -> None:
    st.markdown("\n".join(f"- {line}" for line in lines))


def limitations(summary: Summary) -> None:
    """The summary's limitations, then the sources of the outside events it cites."""
    st.subheader("Limitations")
    bullet_list(summary.limitations)
    if summary.sources:
        with st.expander("Sources for outside events"):
            bullet_list(f"[{label}]({url})" for label, url in summary.sources.items())
