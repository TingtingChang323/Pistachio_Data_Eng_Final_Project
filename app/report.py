"""Build a live report from the current data, as Markdown and as standalone HTML."""

import html
from datetime import datetime

import pandas as pd

import analysis
import db
import model

SECTIONS = ["Q1 · Supply", "Q2 · Demand & trade", "US shipments (ACP)", "Q3 · Markets & prices",
            "Q4 · Price prediction"]


def _md_table(df: pd.DataFrame) -> str:
    df = df.reset_index() if not isinstance(df.index, pd.RangeIndex) else df
    cells = [[_fmt(v) for v in row] for row in df.itertuples(index=False)]
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    rule = "|" + "|".join("---" for _ in df.columns) + "|"
    return "\n".join([head, rule, *("| " + " | ".join(r) + " |" for r in cells)])


def _fmt(v) -> str:
    if isinstance(v, float):
        return "" if pd.isna(v) else (f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}")
    return "" if v is None else str(v)


def _provenance() -> pd.DataFrame:
    return db.sql_frame("""
        SELECT 'USDA PSD' AS source, max(manifest ->> 'retrieved_on') AS retrieved_on FROM raw.usda_psd_snapshots
        UNION ALL SELECT 'FAOSTAT trade', max(manifest ->> 'retrieved_on') FROM raw.fao_trade_snapshots
        UNION ALL SELECT 'FAOSTAT prices', max(manifest ->> 'retrieved_on') FROM raw.fao_prices_snapshots
        UNION ALL SELECT 'ACP reports', 'through ' || max(report_month) FROM raw.acp_reports
    """)


def build(sections: list[str], features: list[str] | None = None) -> list[tuple[str, object]]:
    """Return report blocks: ('h1'|'h2'|'p'|'li'|'table', content)."""
    ws, wt = analysis.world_supply(), analysis.world_trade()
    blocks: list[tuple[str, object]] = [
        ("h1", "Pistachio market report"),
        ("p", f"Generated {datetime.now():%Y-%m-%d %H:%M} from `{db.connection_label()}`. "
              "All figures are read live from the serving tables."),
        ("table", _provenance()),
    ]
    summaries = {}
    if "Q1 · Supply" in sections:
        summaries["Q1 · Supply: did weak harvests lead to tighter global supplies?"] = analysis.q1_supply(ws)
    if "Q2 · Demand & trade" in sections:
        summaries["Q2 · Demand: how have consumption and trade patterns changed?"] = analysis.q2_demand(
            ws, wt, analysis.importer_year())
    if "US shipments (ACP)" in sections:
        s = analysis.us_shipments_summary()
        summaries[s.headline] = analysis.Summary(headline="", findings=s.findings)
    if "Q3 · Markets & prices" in sections:
        summaries["Q3 · Markets and prices: how do volumes relate to unit values and producer prices?"] = (
            analysis.q3_prices(wt, analysis.exporter_year()))
    for title, s in summaries.items():
        blocks.append(("h2", title))
        if s.headline:
            blocks.append(("p", f"**{s.headline}**"))
        blocks += [("li", line) for line in s.findings]
        blocks += [x for name, t in s.tables.items() for x in (("p", f"*{name}*"), ("table", t))]

    if "Q4 · Price prediction" in sections:
        features = features or model.DEFAULT_FEATURES
        df = model.prepare(db.table("price_model_features", "m49, feature_year"))
        preds, scores, coefs, forecasts = model.evaluate(df, features)
        blocks.append(("h2", "Q4 · Prediction: can supply and demand predict next-year producer prices?"))
        best = scores.sort_values("MAE ($/kg)").iloc[0]
        blocks.append(("p", f"**Expanding-window backtest on {len(preds)} out-of-sample predictions "
                            f"(target years {int(preds.target_year.min())}-{int(preds.target_year.max())}). "
                            f"Best method: {best.Method}, MAE ${best['MAE ($/kg)']:.2f}/kg.**"))
        blocks.append(("li", "Features: " + ", ".join(features) + "."))
        blocks.append(("li", "Baseline predicts next year's price equals this year's; 'Drift only' adds the "
                             "average historical change."))
        blocks.append(("table", scores.round(2)))
        if not coefs.empty:
            blocks += [("p", "*Coefficients (per 1 SD, on log price change)*"), ("table", coefs.round(3))]
        if not forecasts.empty:
            blocks += [("p", "*Indicative forecasts*"), ("table", forecasts.round(2))]
    return blocks


def to_markdown(blocks) -> str:
    out = []
    for kind, content in blocks:
        out.append({"h1": lambda c: f"# {c}", "h2": lambda c: f"\n## {c}", "p": str, "li": lambda c: f"- {c}",
                    "table": lambda c: "\n" + _md_table(c) + "\n"}[kind](content))
    return "\n".join(out) + "\n"


def to_html(blocks) -> str:
    def inline(text: str) -> str:
        text = html.escape(text)
        for mark, tag in (("**", "strong"), ("*", "em"), ("`", "code")):
            parts = text.split(mark)
            text = "".join(p if i % 2 == 0 else f"<{tag}>{p}</{tag}>" for i, p in enumerate(parts))
        return text

    body, in_list = [], False
    for kind, content in blocks:
        if kind != "li" and in_list:
            body.append("</ul>")
            in_list = False
        if kind == "li" and not in_list:
            body.append("<ul>")
            in_list = True
        if kind == "table":
            df = content.reset_index() if not isinstance(content.index, pd.RangeIndex) else content
            head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
            rows = "".join("<tr>" + "".join(f"<td>{html.escape(_fmt(v))}</td>" for v in r) + "</tr>"
                           for r in df.itertuples(index=False))
            body.append(f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>")
        else:
            tag = {"h1": "h1", "h2": "h2", "p": "p", "li": "li"}[kind]
            body.append(f"<{tag}>{inline(content)}</{tag}>")
    if in_list:
        body.append("</ul>")
    style = ("body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;"
             "color:#191919;line-height:1.5}table{border-collapse:collapse;margin:.5rem 0 1rem;font-size:.9rem}"
             "th,td{border-bottom:1px solid #ddd;padding:.3rem .6rem;text-align:right}"
             "th:first-child,td:first-child{text-align:left}h2{margin-top:2rem}code{font-size:.85em}")
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Pistachio market report</title>"
            f"<style>{style}</style></head><body>{''.join(body)}</body></html>")
