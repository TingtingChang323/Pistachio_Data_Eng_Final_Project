"""The page template shared by the Q1-Q4 views: header, answer, KPI cards, sections, emphasized
tables, the key insights, the limitations card and source chips. Styles live in app/style.css."""

from collections.abc import Iterable
from html import escape

import pandas as pd
import streamlit as st

import theme
from src.analysis import report
from src.analysis.summary import Insight, Kpi, Summary

REVEAL_STEP_MS = 80  # cards fade in one after another


def bullet_list(lines: Iterable[str]) -> None:
    st.markdown("\n".join(f"- {line}" for line in lines))


def hero(eyebrow: str, title: str, photo: str, text: str = "", compact: bool = False) -> None:
    """A banner photo with a dark-to-clear gradient, the title in white over the dark side, and the credit."""
    st.html(f'<div class="pst-hero{" compact" if compact else ""} pst-reveal" '
            f'style="background-image:url({theme.photo(photo)})"><div class="pst-hero-text">'
            f'<div class="pst-eyebrow">{escape(eyebrow)}</div><h1>{escape(title)}</h1>'
            + (f"<p>{escape(text)}</p>" if text else "")
            + f'</div><div class="pst-hero-credit">{theme.photo_credit(photo)}</div></div>')


def page_header(number: str, topic: str, question: str, photo: str) -> None:
    hero(f"{number} · {topic}", question, photo, compact=True)


def answer_card(text: str, eyebrow: str = "The answer") -> None:
    st.html(f'<div class="pst-answer pst-reveal" style="animation-delay:{REVEAL_STEP_MS}ms">'
            f'<div class="pst-eyebrow">{escape(eyebrow)}</div>'
            f'<p class="pst-answer-text">{escape(text)}</p></div>')


def kpi_row(kpis: list[Kpi]) -> None:
    if not kpis:
        return
    cards = "".join(
        f'<div class="pst-kpi tone-{kpi.tone} pst-reveal" style="animation-delay:{(i + 2) * REVEAL_STEP_MS}ms">'
        f'<div class="pst-kpi-value">{escape(kpi.value)}</div>'
        f'<div class="pst-kpi-label">{escape(kpi.label)}</div>'
        + (f'<div class="pst-kpi-note">{escape(kpi.note)}</div>' if kpi.note else "") + "</div>"
        for i, kpi in enumerate(kpis))
    st.html(f'<div class="pst-kpis" style="grid-template-columns:repeat({len(kpis)}, 1fr)">{cards}</div>')


def section(title: str, caption: str = "") -> None:
    st.html(f'<div class="pst-section"><h3>{escape(title)}</h3>'
            + (f"<p>{escape(caption)}</p>" if caption else "") + "</div>")


def styled_table(df: pd.DataFrame, marks: list[tuple[int, str, str]]) -> None:
    """A small table as static HTML, so headers wrap and it fits the page, with its key cells marked:
    pistachio green for the result, husk for an outside shock."""
    st.html(f'<div class="pst-table-wrap">{report.styled_table(df, marks)}</div>')


def emphasized_table(summary: Summary, name: str) -> None:
    styled_table(summary.tables[name], summary.emphasis.get(name, []))


def key_insights(insights: list[Insight], implication: str = "") -> None:
    """Text first: each insight is a numbered claim with one or two sentences, the number beside it as
    support. What it means closes the block."""
    if not insights and not implication:
        return
    st.html(f'<div class="pst-insights pst-reveal">{report.insights_html(insights, implication)}</div>')


UNITS = (
    "<strong>t</strong> = metric ton (1,000 kg). <strong>k t</strong> = thousand metric tons, so 1,132k t is "
    "1,132,000 t. USDA PSD production, stocks and consumption are in-shell weight (USDA converts kernels to "
    "in-shell). FAOSTAT trade covers in-shell pistachios only. ACP figures are the pounds handlers report, "
    "converted to metric tons, at the weight of each product form (in-shell or kernels). Prices are US$ per kg."
)


def units_note() -> None:
    """How weights and prices are measured; opens each Data & method tab."""
    st.html(f'<div class="pst-note"><div class="pst-eyebrow">Units</div><p>{UNITS}</p></div>')


def limitations_card(summary: Summary) -> None:
    items = "".join(f"<li>{escape(line)}</li>" for line in summary.limitations)
    st.html(f'<div class="pst-card pst-limits"><h4>Limitations</h4><ul>{items}</ul></div>')


def sources(summary: Summary) -> None:
    if not summary.sources:
        return
    chips = "".join(f'<a href="{escape(source.url)}" target="_blank" rel="noopener" title="{escape(source.event)}">'
                    f'{escape(source.name)} · {source.year}</a>' for source in summary.sources)
    st.html(f'<div class="pst-sources"><span class="pst-eyebrow">Sources for outside events</span>{chips}</div>')


def limitations(summary: Summary) -> None:
    """Limitations and sources: the closing block of every question page."""
    limitations_card(summary)
    sources(summary)
