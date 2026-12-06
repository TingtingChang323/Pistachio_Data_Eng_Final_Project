"""Build a live report from the current data, as Markdown and as standalone HTML.

A report is a list of blocks, (kind, content):
    h1, h2, h3, p, li  text (Markdown-style **bold**, *italic* and `code` allowed)
    answer             the one-sentence answer to a question
    insights           (list[Insight], implication): the key insights and what they mean
    kpis               list[Kpi]
    chart              an Altair chart (HTML only; Markdown names it)
    table              (DataFrame, marks) where marks are (row, column, tone) cells to emphasize
"""

import html
import json
import re
from datetime import datetime

import altair as alt
import pandas as pd

from src.analysis import figures, loaders, palette, q1_supply, q2_demand, q3_prices, q4_prediction
from src.analysis.summary import Insight, Summary
from src.common.database import connection_label

SECTIONS = ["Q1 · Supply", "Q2 · Demand & trade", "US shipments (ACP)", "Q3 · Markets & prices",
            "Q4 · Price prediction"]
QUESTIONS = {
    "Q1 · Supply": "Did weak harvests lead to tighter global supplies?",
    "Q2 · Demand & trade": "How have consumption and trade patterns changed?",
    "Q3 · Markets & prices": "How do trade volumes relate to unit values and producer prices?",
    "Q4 · Price prediction": "Can harvest, stocks and export demand predict next year's producer price?",
}
# Inline cell styles, so the emphasis survives in the app, the downloaded HTML and e-mail clients alike.
# Key cells are a light green, far from the dark green header, so a marked cell never reads as a header.
TONES = {"answer": f"background-color: {palette.PISTACHIO_LIGHT}; color: {palette.INK}; font-weight: 700",
         "shock": f"background-color: {palette.HUSK}; color: {palette.INK}; font-weight: 700"}


def number_format(column: pd.Series):
    """Thousands as integers; prices and correlations to 2 places; the rest to 1. Decided per value,
    because some tables hold one measure per row (tonnes next to percentages in the same column)."""
    places = 2 if "$" in str(column.name) or str(column.name).startswith("r,") else 1
    return lambda v: f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.{places}f}"


def _formats(df: pd.DataFrame) -> dict:
    return {c: number_format(df[c]) for c in df.columns if df[c].dtype.kind == "f"}


MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def _text_cell(value) -> str:
    """Escape a text cell and turn its Markdown links into links that open in a new tab."""
    return MD_LINK.sub(r'<a href="\2" target="_blank" rel="noopener">\1&nbsp;↗</a>', html.escape(str(value)))


HEADER_LINE_CHARS = 14  # longer headers split into two lines, so narrow number columns keep a two-line header


def _header(label) -> str:
    """The column header on at most two lines, split at the space that makes the lines most even."""
    words = str(label).split()
    if len(str(label)) <= HEADER_LINE_CHARS or len(words) < 2:
        return html.escape(str(label))
    cut = min(range(1, len(words)),
              key=lambda i: max(len(" ".join(words[:i])), len(" ".join(words[i:]))))
    return f'{html.escape(" ".join(words[:cut]))}<br>{html.escape(" ".join(words[cut:]))}'


def _plain(df: pd.DataFrame) -> pd.DataFrame:
    return df.reset_index().rename(columns={"index": ""}) if not isinstance(df.index, pd.RangeIndex) else df


def styled_table(df: pd.DataFrame, marks: list[tuple[int, str, str]]) -> str:
    """The table as HTML with class pst-table, numbers right-aligned and the marked cells emphasized."""
    df = _plain(df)
    styles = pd.DataFrame("", index=df.index, columns=df.columns)
    for row, column, tone in marks:
        styles.iloc[row, df.columns.get_loc(column)] = TONES[tone]
    numeric = list(df.select_dtypes("number").columns)
    text = {c: _text_cell for c in df.columns if c not in numeric}
    return (df.style.apply(lambda _: styles, axis=None)
            .format({**_formats(df), **text}, na_rep="–")
            .format_index(_header, axis="columns")
            .set_properties(subset=numeric, **{"text-align": "right"})
            .set_table_attributes('class="pst-table"')
            .hide(axis="index")
            .to_html())


def _section(title: str, s: Summary, charts: list[alt.TopLevelMixin]) -> list[tuple[str, object]]:
    blocks: list[tuple[str, object]] = [("h2", title)]
    if s.headline:
        blocks.append(("answer", s.headline))
    if s.kpis:
        blocks.append(("kpis", s.kpis))
    blocks += [("chart", chart) for chart in charts]
    if s.insights or s.implication:
        blocks += [("h3", "Key insights"), ("insights", (s.insights, s.implication))]
    for name, table in s.tables.items():
        blocks += [("h3", name), ("table", (table, s.emphasis.get(name, [])))]
    if s.limitations:
        blocks += [("h3", "Limitations"), *(("li", line) for line in s.limitations)]
    return blocks


def build(sections: list[str], features: list[str] | None = None) -> list[tuple[str, object]]:
    ws, wt, events = loaders.world_supply(), loaders.world_trade(), loaders.market_events()
    parts: dict[str, tuple[Summary, list]] = {}
    if "Q1 · Supply" in sections:
        s = q1_supply.summarize(ws, events, loaders.us_inventory())
        parts["Q1 · Supply"] = s, [figures.production_by_producer(ws, events)]
    if "Q2 · Demand & trade" in sections:
        s = q2_demand.summarize(ws, wt, loaders.importer_year(), events)
        parts["Q2 · Demand & trade"] = s, [figures.consumption_change(ws, events),
                                           figures.importer_change(s.tables[q2_demand.IMPORTER_TABLE])]
    if "US shipments (ACP)" in sections:
        s = q2_demand.summarize_us_shipments(loaders.us_shipments(), loaders.us_export_destinations())
        parts["US shipments (ACP)"] = Summary(headline="", insights=s.insights), []
    if "Q3 · Markets & prices" in sections:
        s = q3_prices.summarize(wt, loaders.exporter_year(), events)
        parts["Q3 · Markets & prices"] = s, [figures.shock_price_response(s.tables[q3_prices.SHOCK_TABLE])]
    if "Q4 · Price prediction" in sections:
        s = q4_prediction.summarize(q4_prediction.prepare(loaders.price_model_features()),
                                    features or q4_prediction.DEFAULT_FEATURES)
        parts["Q4 · Price prediction"] = s, [figures.error_by_method(s.tables[q4_prediction.FEATURE_SET_TABLE])]

    blocks: list[tuple[str, object]] = [
        ("h1", "Pistachio market report"),
        ("p", f"Generated {datetime.now():%Y-%m-%d %H:%M} from `{connection_label()}`. "
              "Every figure is read live from the pipeline's serving tables."),
    ]
    answered = [(name, s) for name, (s, _) in parts.items() if s.headline]
    if answered:
        blocks.append(("h2", "Executive summary"))
        blocks += [("li", f"**{name}.** {s.headline}") for name, s in answered]
    sources = []
    for name, (s, charts) in parts.items():
        title = f"{name}: {QUESTIONS[name]}" if name in QUESTIONS else name
        blocks += _section(title, s, charts)
        sources += [source for source in s.sources if source not in sources]
    if sources:
        blocks.append(("h2", "Sources for outside events"))
        blocks += [("li", f"{src.name} ({src.year}): {src.event}. {src.url}") for src in sources]
    blocks += [("h2", "Data retrieval dates"), ("table", (loaders.read_metadata("source_retrieval_dates"), []))]
    return blocks


def chart_title(chart: alt.TopLevelMixin) -> str:
    title = chart.to_dict().get("title", "")
    return title.get("text", "") if isinstance(title, dict) else str(title)


def _md_table(df: pd.DataFrame, marks: list[tuple[int, str, str]]) -> str:
    df = _plain(df)
    formats = _formats(df)
    bold = {(row, column) for row, column, _ in marks}

    def cell(row: int, column: str, value) -> str:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return ""
        text = formats[column](value) if column in formats else str(value)
        return f"**{text}**" if (row, column) in bold else text

    head = "| " + " | ".join(map(str, df.columns)) + " |"
    rule = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(cell(i, c, df.at[i, c]) for c in df.columns) + " |" for i in df.index]
    return "\n".join([head, rule, *rows])


def to_markdown(blocks) -> str:
    out = []
    for kind, content in blocks:
        if kind == "kpis":
            out.append("\n".join(f"- **{k.value}** {k.label}" + (f" ({k.note})" if k.note else "") for k in content))
        elif kind == "chart":
            out.append(f"\n*Chart: {chart_title(content)} (in the HTML report).*\n")
        elif kind == "table":
            out.append("\n" + _md_table(*content) + "\n")
        elif kind == "insights":
            out.append(_md_insights(*content))
        else:
            out.append({"h1": "# {}", "h2": "\n## {}", "h3": "\n### {}", "p": "{}", "li": "- {}",
                        "answer": "\n> **{}**\n"}[kind].format(content))
    return "\n".join(out) + "\n"


def _inline(text: str) -> str:
    text = html.escape(text)
    for mark, tag in (("**", "strong"), ("*", "em"), ("`", "code")):
        parts = text.split(mark)
        text = "".join(p if i % 2 == 0 else f"<{tag}>{p}</{tag}>" for i, p in enumerate(parts))
    return text


def insights_html(insights: list[Insight], implication: str = "") -> str:
    """Numbered insights, text first with the number beside it, then what they mean."""
    rows = []
    for number, insight in enumerate(insights, 1):
        stat = ""
        if insight.value:
            source = f'<div class="pst-insight-source">{html.escape(insight.source)}</div>' if insight.source else ""
            stat = (f'<div class="pst-insight-stat"><div class="pst-insight-value">{html.escape(insight.value)}</div>'
                    f'<div class="pst-insight-label">{html.escape(insight.value_label)}</div>{source}</div>')
        rows.append(f'<div class="pst-insight"><div class="pst-insight-num">{number:02d}</div>'
                    f'<div class="pst-insight-body"><h4>{html.escape(insight.title)}</h4>'
                    f'<p>{html.escape(insight.text)}</p></div>{stat}</div>')
    meaning = (f'<div class="pst-meaning"><div class="pst-eyebrow">What it means</div>'
               f'<p>{html.escape(implication)}</p></div>' if implication else "")
    return "".join(rows) + meaning


def _md_insights(insights: list[Insight], implication: str) -> str:
    lines = [f"{n}. **{i.title}.** {i.text}" for n, i in enumerate(insights, 1)]
    if implication:
        lines.append(f"\n**What it means.** {implication}")
    return "\n".join(lines)


def _html_kpis(kpis) -> str:
    cards = "".join(f'<div class="kpi tone-{k.tone}"><div class="value">{html.escape(k.value)}</div>'
                    f'<div class="label">{html.escape(k.label)}</div>'
                    + (f'<div class="note">{html.escape(k.note)}</div>' if k.note else "") + "</div>" for k in kpis)
    return f'<div class="kpis">{cards}</div>'


STYLE = f"""
body {{ font-family: Inter, system-ui, sans-serif; max-width: 1040px; margin: 2.5rem auto; padding: 0 1.2rem;
       color: {palette.INK}; background: {palette.SHELL}; line-height: 1.55; }}
h1, h2, h3 {{ font-family: Fraunces, Georgia, serif; }}
h1 {{ font-size: 2.2rem; margin: 0 0 .3rem; padding: 1.4rem 1.6rem; border-radius: 1rem;
     background: linear-gradient(115deg, {palette.KERNEL} 0%, #DDEBC9 55%, {palette.PISTACHIO} 140%); }}
h2 {{ margin-top: 2.6rem; padding-bottom: .3rem; border-bottom: 2px solid {palette.PISTACHIO}; }}
h3 {{ margin: 1.6rem 0 .5rem; font-size: 1.1rem; }}
.answer {{ margin: 1rem 0; padding: 1rem 1.3rem; background: #FFF; border: 1px solid #E4DCC8;
          border-left: 6px solid {palette.PISTACHIO_DARK}; border-radius: .8rem;
          font-family: Fraunces, Georgia, serif; font-size: 1.2rem; line-height: 1.4; }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: .8rem; margin: 1rem 0; }}
.kpi {{ background: #FFF; border: 1px solid #E4DCC8; border-top: 4px solid {palette.CONTEXT_GRAY};
       border-radius: .8rem; padding: .9rem 1rem; }}
.kpi.tone-answer {{ border-top-color: {palette.PISTACHIO_DARK}; }}
.kpi.tone-shock {{ border-top-color: {palette.INK}; }}
.kpi .value {{ font-size: 1.7rem; font-weight: 700; font-variant-numeric: tabular-nums; }}
.kpi .label {{ font-weight: 600; font-size: .92rem; }}
.kpi .note {{ color: {palette.MUTED}; font-size: .82rem; }}
.chart {{ width: 100%; margin: 1rem 0; }}
.table-wrap {{ overflow-x: auto; border: 1px solid #E4DCC8; border-radius: .7rem; background: #FFF; }}
table.pst-table {{ width: 100%; border-collapse: collapse; font-size: .88rem; font-variant-numeric: tabular-nums; }}
table.pst-table th {{ padding: .6rem .7rem; text-align: left; vertical-align: bottom; font-size: .82rem;
                     font-weight: 700; background: {palette.PISTACHIO_DARK}; color: #FFF;
                     border-bottom: 1px solid {palette.INK}; white-space: nowrap; }}
table.pst-table td {{ padding: .5rem .7rem; border-bottom: 1px solid {palette.HUSK}; }}
table.pst-table td:first-child {{ white-space: nowrap; }}
table.pst-table a {{ color: {palette.PISTACHIO_DARK}; font-weight: 600; text-decoration: none; white-space: nowrap; }}
.pst-insights {{ background: #FFF; border: 1px solid #E4DCC8; border-radius: .9rem; overflow: hidden; }}
.pst-insight {{ display: grid; grid-template-columns: 2.6rem 1fr 190px; gap: 1rem; padding: 1.1rem 1.3rem;
               border-bottom: 1px solid {palette.HUSK}; }}
.pst-insight-num {{ font-family: Fraunces, Georgia, serif; font-size: 1.3rem; color: {palette.PISTACHIO_DARK}; }}
.pst-insight-body h4 {{ margin: 0 0 .3rem; font-size: 1.05rem; }}
.pst-insight-body p {{ margin: 0; }}
.pst-insight-stat {{ align-self: start; padding: .6rem .8rem; border-radius: .6rem; background: {palette.KERNEL}; }}
.pst-insight-value {{ font-size: 1.35rem; font-weight: 700; font-variant-numeric: tabular-nums; }}
.pst-insight-label {{ font-size: .8rem; color: {palette.MUTED}; line-height: 1.3; }}
.pst-insight-source {{ margin-top: .3rem; font-size: .72rem; font-weight: 600; color: {palette.PISTACHIO_DARK}; }}
.pst-meaning {{ padding: 1.1rem 1.3rem; background: {palette.KERNEL}; }}
.pst-meaning p {{ margin: .2rem 0 0; }}
.pst-eyebrow {{ font-size: .75rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase;
               color: {palette.PISTACHIO_DARK}; }}
code {{ font-size: .85em; }}
"""


def to_html(blocks) -> str:
    body, in_list, scripts = [], False, []
    for kind, content in blocks:
        if kind != "li" and in_list:
            body.append("</ul>")
            in_list = False
        if kind == "li" and not in_list:
            body.append("<ul>")
            in_list = True
        if kind == "kpis":
            body.append(_html_kpis(content))
        elif kind == "chart":
            div = f"chart{len(scripts)}"
            body.append(f'<div class="chart" id="{div}"></div>')
            spec = content.properties(width="container").to_dict()
            scripts.append(f"vegaEmbed('#{div}', {json.dumps(spec)}, {{actions: false}});")
        elif kind == "table":
            body.append(f'<div class="table-wrap">{styled_table(*content)}</div>')
        elif kind == "answer":
            body.append(f'<div class="answer">{_inline(content)}</div>')
        elif kind == "insights":
            body.append(f'<div class="pst-insights">{insights_html(*content)}</div>')
        else:
            body.append(f"<{kind}>{_inline(content)}</{kind}>")
    if in_list:
        body.append("</ul>")
    cdn = "https://cdn.jsdelivr.net/npm"
    libs = "".join(f'<script src="{cdn}/{name}@{version}"></script>' for name, version in
                   (("vega", alt.VEGA_VERSION), ("vega-lite", alt.VEGALITE_VERSION),
                    ("vega-embed", alt.VEGAEMBED_VERSION)))
    fonts = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:wght@600'
             '&family=Inter:wght@400;600;700&display=swap">')
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Pistachio market report</title>"
            f"{fonts}{libs}<style>{STYLE}</style></head><body>{''.join(body)}"
            f"<script>{''.join(scripts)}</script></body></html>")
