"""Pipeline architecture: where the data comes from, how it is cleaned, and the bronze, silver and gold
tables it lands in. Row counts, quality-log totals and gold lineage are read live; the rest describes
src/<dataset>/, sql/raw_clean/ and sql/serving/."""

from html import escape

import streamlit as st

import components
from src.analysis import loaders
from src.analysis.summary import Kpi
from src.serving import lineage

# One lane per source, left to right: where it comes from, how it lands, its bronze and silver tables.
LANES = [
    {"key": "acp", "name": "ACP monthly reports", "org": "Administrative Committee for Pistachios",
     "format": "PDF · one per month", "url": "https://acpistachios.org/industry-resources/shipment-reports/",
     "land": "Download each month's PDF, hash it (SHA-256), write manifest.json",
     "parse": "pdfplumber reads the printed tables cell by cell",
     "bronze": ["raw.acp_reports", "raw.acp_inventory", "raw.acp_shipments", "raw.acp_export_destinations"],
     "silver": ["clean.acp_inventory", "clean.acp_shipments", "clean.acp_export_destinations"]},
    {"key": "usda_psd", "name": "USDA PSD", "org": "USDA Foreign Agricultural Service",
     "format": "Excel export · psd.xls", "url": "https://apps.fas.usda.gov/PSDOnline/app/index.html#/app/advQuery",
     "land": "Register the download by date and SHA-256",
     "parse": "Every sheet row loaded as printed",
     "bronze": ["raw.usda_psd_snapshots", "raw.usda_psd_rows"],
     "silver": ["clean.usda_psd_pistachios"]},
    {"key": "fao_trade", "name": "FAOSTAT trade", "org": "UN Food and Agriculture Organization",
     "format": "8.5 GB CSV in a zip", "url": "https://www.fao.org/faostat/en/#data/TM",
     "land": "Stream the zip without unpacking; keep item 223 (pistachios, in shell)",
     "parse": "Records and code lists loaded with their source cells",
     "bronze": ["raw.fao_trade_snapshots", "raw.fao_trade_rows", "raw.fao_trade_code_lists"],
     "silver": ["clean.fao_pistachio_trade"]},
    {"key": "fao_prices", "name": "FAOSTAT prices", "org": "UN Food and Agriculture Organization",
     "format": "CSV export", "url": "https://www.fao.org/faostat/en/#data/PP",
     "land": "Register the download by date and SHA-256",
     "parse": "16 source cells per row, kept as printed",
     "bronze": ["raw.fao_prices_snapshots", "raw.fao_prices_rows"],
     "silver": ["clean.fao_pistachio_producer_prices"]},
]

# Gold tables by the kind of table they are (every table in src/serving/build.py appears once).
GOLD_GROUPS = [
    ("Dimension", "Conformed keys shared by every source", ["serving.dim_country"]),
    ("Facts", "One row per stated grain", ["serving.supply_balance", "serving.trade_flows",
                                          "serving.us_shipments_monthly", "serving.us_export_destinations_monthly",
                                          "serving.us_inventory_monthly"]),
    ("Aggregates", "Rolled up for the questions", ["serving.exporter_year", "serving.importer_year",
                                                   "serving.world_supply_year", "serving.world_trade_year"]),
    ("Features", "Model-ready, leak-checked", ["serving.price_model_features"]),
    ("Reference", "Curated outside events", ["serving.market_events"]),
]

CONSUMERS = [("Market Explorer", "This app: Q1–Q4 pages and the data explorer"),
             ("Live report", "Markdown / HTML download built from the same tables"),
             ("Analysis library", "src/analysis: pandas results, tested without a database")]

# How each source is cleaned: the main rules in src/<dataset>/clean.py, in the order they run.
CLEANING = {
    "acp": [
        ("Parse", "Turn printed weights like “1,234,567” into integer pounds; keep signed inventory adjustments."),
        ("Validate", "Stop on duplicate observations, invalid dates or unparseable weights."),
        ("Fill", "Blank destination cells become 0, marked value_status = 'inferred_zero' so they stay visible."),
        ("Reconcile", "Row and region totals, destinations vs the export shipment total, and the inventory "
                      "account (carryover → gross → adjusted → marketable) must add up."),
        ("Cross-check", "acp_checks.sql compares reports with each other: YTD roll-forward, inventory "
                        "continuity across crop years, prior-year comparatives."),
    ],
    "usda_psd": [
        ("Parse", "Strip grouping commas and store integer metric tons, in-shell basis."),
        ("Validate", "Stop on duplicate rows or negative quantities; missing values stay NULL and are flagged."),
        ("Classify", "Tag each geography as an individual country, a region (e.g. EU) or the world."),
        ("Reconcile", "Total supply must equal total distribution, and each year's ending stocks must equal "
                      "next year's beginning stocks."),
        ("Flag", "Geography-years reported as all zeros are kept and flagged, not silently dropped."),
    ],
    "fao_trade": [
        ("Scope", "Keep item 223 only and the analysis years; record how many source records were scanned and kept."),
        ("Reshape", "Pair each quantity row with its value row, so one row holds reporter, partner, year and flow."),
        ("Conform", "Map FAO country codes to UN M49 and reconcile country-name variants."),
        ("Derive", "Compute unit value (USD/kg); mark outliers and values that cannot be computed."),
        ("Flag", "Self-trade, one-sided flows, non-official estimates and zero/positive mismatches are logged."),
        ("Reconcile", "Clean totals must match the raw sums before the snapshot is published."),
    ],
    "fao_prices": [
        ("Parse", "Remove the byte-order mark while reading; every row must have its 16 source columns."),
        ("Validate", "Every row must be the annual USD-per-tonne price of in-shell pistachios; no duplicate keys."),
        ("Convert", "Add USD per kg next to USD per tonne, to compare with trade unit values."),
        ("Flag", "Prices repeated from the previous year, sparse coverage and series that end early are logged."),
        ("Reconcile", "Row count and totals must match the raw rows before publishing."),
    ],
}

STAGES = [
    ("setup", "Create the raw and clean tables", "sql/raw_clean/<dataset>.sql"),
    ("extract", "Download or register each source file, write its SHA-256 manifest, optional S3 archive",
     "src/<dataset>/extract.py"),
    ("ingestion", "Load every source cell into bronze, in one transaction", "src/<dataset>/ingestion.py"),
    ("clean", "Validate, reshape, reconcile and publish silver; write the quality log", "src/<dataset>/clean.py"),
    ("serving", "Rebuild the 12 gold tables in dependency order", "src/serving/build.py"),
    ("checks", "Cross-report and serving checks; any failure fails the run", "sql/quality_checks/"),
]

PRINCIPLES = [
    ("Reproducible", "Every source file is identified by SHA-256 and archived in a versioned S3 bucket; "
                     "a changed file under the same name fails the upload."),
    ("Idempotent", "Every step reruns safely: loads skip rows already present, clean and gold tables are replaced."),
    ("Traceable", "Silver rows keep foreign keys to the exact bronze source row they came from."),
    ("Fail loudly", "Critical checks stop publication after all of them run, so one run reports every problem."),
    ("Atomic", "Each load, publish and gold table build is one transaction: a failure leaves the last good table."),
    ("Least privilege", "Analysts read as team; only the pipeline's postgres role writes raw and clean."),
]

LAYER_COLORS = {"source": ("#FFFFFF", "#6B6F5E"), "raw": ("#F6E6D6", "#A8652E"),
                "clean": ("#ECEEF1", "#6E7480"), "serving": ("#FBEFCF", "#B8861F")}


def chip(table: str, counts: dict[str, int]) -> str:
    rows = counts.get(table)
    count = f'<span class="pst-arch-count">{rows:,}</span>' if rows is not None else ""
    name = escape(table.split(".", 1)[1]).replace("_", "_<wbr>")  # long names wrap at underscores
    return f'<div class="pst-arch-chip"><code>{name}</code>{count}</div>'


def arrow(row: str = "") -> str:
    return f'<div class="pst-arch-arrow" style="{row}">→</div>'


def flow_diagram(counts: dict[str, int]) -> str:
    heads = ["Sources", "Land & register", "Bronze · raw", "Silver · clean", "Gold · serving", "Use"]
    head_classes = ["", "", "bronze", "silver", "gold", ""]
    html = "".join(f'<div class="pst-arch-head {cls}" style="grid-column:{2 * i + 1}">{escape(h)}</div>'
                   for i, (h, cls) in enumerate(zip(heads, head_classes)))
    for lane_index, lane in enumerate(LANES):
        r = f"grid-row:{lane_index + 2}"
        html += (f'<div class="pst-arch-card source" style="{r}"><div class="pst-arch-title">'
                 f'<a href="{lane["url"]}" target="_blank" rel="noopener">{escape(lane["name"])}</a></div>'
                 f'<div class="pst-arch-sub">{escape(lane["org"])}</div>'
                 f'<div class="pst-arch-tag">{escape(lane["format"])}</div></div>')
        html += arrow(r)
        html += (f'<div class="pst-arch-card land" style="{r}"><div class="pst-arch-sub">{escape(lane["land"])}</div>'
                 f'<div class="pst-arch-tag">manifest.json · S3</div></div>')
        html += arrow(r)
        html += (f'<div class="pst-arch-card bronze" style="{r}"><div class="pst-arch-sub">{escape(lane["parse"])}'
                 f'</div>{"".join(chip(t, counts) for t in lane["bronze"])}</div>')
        html += arrow(r)
        html += (f'<div class="pst-arch-card silver" style="{r}">'
                 f'{"".join(chip(t, counts) for t in lane["silver"])}</div>')
        html += arrow(r)
    span = f"grid-row:2 / span {len(LANES)}"
    groups = "".join(f'<div class="pst-arch-group"><div class="pst-arch-group-name">{escape(name)}'
                     f'<span>{escape(note)}</span></div>{"".join(chip(t, counts) for t in tables)}</div>'
                     for name, note, tables in GOLD_GROUPS)
    html += (f'<div class="pst-arch-card gold" style="grid-column:9;{span}">{groups}'
             f'<div class="pst-arch-file">+ data/external/market_events.csv</div></div>')
    html += arrow(f"grid-column:10;{span}")
    html += (f'<div class="pst-arch-card use" style="grid-column:11;{span}">'
             + "".join(f'<div class="pst-arch-use"><div class="pst-arch-title">{escape(name)}</div>'
                       f'<div class="pst-arch-sub">{escape(note)}</div></div>' for name, note in CONSUMERS)
             + "</div>")
    footer_row = f"grid-row:{len(LANES) + 2}"
    stores = ["Public websites and portals", "data/raw (local) · s3://pistachio-project (versioned)",
              "PostgreSQL on AWS RDS · schema raw", "PostgreSQL · schema clean + CSV in data/clean",
              "PostgreSQL · schema serving", "Streamlit · reads as team"]
    html += "".join(f'<div class="pst-arch-store" style="grid-column:{2 * i + 1};{footer_row}">{escape(s)}</div>'
                    for i, s in enumerate(stores))
    return f'<div class="pst-arch-scroll"><div class="pst-arch">{html}</div></div>'


def layer_card(title: str, tone: str, rows: list[tuple[str, str]], example: str) -> str:
    body = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in rows)
    return (f'<div class="pst-card pst-layer {tone}"><h4>{escape(title)}</h4><dl>{body}</dl>'
            f'<pre>{escape(example)}</pre></div>')


def lineage_dot(counts: dict[str, int], focus: str | None) -> str:
    """Graphviz DOT for the whole pipeline; with a focus table, everything outside its upstream is faded.
    Each source's bronze tables are one node here: the flow diagram above lists them."""
    bronze_of = {t: f"raw.{lane['key']}" for lane in LANES for t in lane["bronze"]}
    bronze_rows = {f"raw.{lane['key']}": sum(counts.get(t, 0) for t in lane["bronze"]) for lane in LANES}
    bronze_label = {f"raw.{lane['key']}": f"{lane['name']} · {len(lane['bronze'])} tables" for lane in LANES}
    edges = [(lane["name"], f"raw.{lane['key']}") for lane in LANES]
    edges += [(path, table) for table, path in lineage.FILE_SOURCES.items()]
    for up, down in lineage.edges():
        pair = (bronze_of.get(up, up), down)
        if pair not in edges:
            edges.append(pair)

    keep = None
    if focus:
        keep, frontier = {focus}, [focus]
        while frontier:
            node = frontier.pop()
            for up, down in edges:
                if down == node and up not in keep:
                    keep.add(up)
                    frontier.append(up)

    def layer(node: str) -> str:
        schema = node.split(".", 1)[0]
        return schema if schema in ("raw", "clean", "serving") else "source"

    def node_line(node: str) -> str:
        fill, line = LAYER_COLORS[layer(node)]
        if node in bronze_label:
            name, rows = bronze_label[node], bronze_rows[node]
        elif layer(node) == "source":
            name, rows = node, None
        else:
            name, rows = node.split(".", 1)[1], counts.get(node)
        label = f"<<b>{escape(name)}</b>" + (
            f'<br/><font point-size="11" color="#6B6F5E">{rows:,} rows</font>' if rows is not None else "") + ">"
        faded = keep is not None and node not in keep
        style = "rounded,filled,dashed" if layer(node) == "source" else "rounded,filled"
        return (f'"{node}" [label={label}, style="{style}", fillcolor="{"#F7F5F0" if faded else fill}", '
                f'color="{"#DDD8CC" if faded else line}", fontcolor="{"#B9B4A7" if faded else "#23301A"}"];')

    nodes = [n for edge in edges for n in edge]
    nodes = sorted(set(nodes), key=nodes.index)
    clusters = {"source": "Sources", "raw": "Bronze · raw", "clean": "Silver · clean", "serving": "Gold · serving"}
    body = ""
    for key, title in clusters.items():
        members = [n for n in nodes if layer(n) == key]
        lines = "\n".join(node_line(n) for n in members)
        # Sources, bronze and silver each sit in one row; gold spreads over the ranks its joins need.
        same = "" if key == "serving" else "{rank=same; " + " ".join(f'"{n}";' for n in members) + "}"
        body += (f'subgraph cluster_{key} {{ label="{title}"; fontname="Helvetica-Bold"; fontsize=15; '
                 f'fontcolor="#6B6F5E"; color="#E4DCC8"; style="rounded"; margin=14;\n{lines}\n{same}\n}}\n')

    def edge_color(up: str, down: str) -> str:
        if keep is None:
            return "#8A8E7D"
        return "#4F7A28" if up in keep and down in keep else "#ECE7DC"

    links = "\n".join(f'"{up}" -> "{down}" [color="{edge_color(up, down)}"];' for up, down in edges)
    return ('digraph pipeline { rankdir=TB; bgcolor="transparent"; nodesep=0.2; ranksep=0.45; newrank=true; '
            'node [shape=box, fontname="Helvetica", fontsize=14, margin="0.15,0.06"]; '
            f'edge [arrowsize=0.7, penwidth=1.3];\n{body}{links}\n}}')


# ---------------------------------------------------------------- page

components.hero("Data engineering", "How the data gets here", "supply_banner",
                "Four public sources, one PostgreSQL warehouse, three medallion layers. Every number on the "
                "question pages can be traced back to the exact source row and file it came from.", compact=True)

row_counts = loaders.read_metadata("layer_row_counts")
counts = dict(zip(row_counts.table_name, row_counts.row_count.astype(int)))
by_layer = row_counts.groupby("layer").agg(tables=("table_name", "size"), rows=("row_count", "sum"))


def layer_kpi(label: str, title: str, tone: str = "context") -> Kpi:
    if label not in by_layer.index:
        return Kpi("—", title, "not built yet", tone)
    tables, rows = by_layer.loc[label, "tables"], int(by_layer.loc[label, "rows"])
    return Kpi(f"{tables} tables", title, f"{rows:,} rows", tone)


components.kpi_row([
    Kpi(f"{len(LANES)} sources", "Public datasets", "USDA PSD, FAOSTAT trade and prices, ACP"),
    layer_kpi("bronze (raw)", "Bronze · raw"),
    layer_kpi("silver (clean)", "Silver · clean"),
    layer_kpi("gold (serving)", "Gold · serving", tone="answer"),
])

components.section("End to end", "Each source runs extract → ingestion → clean in its own lane; the gold layer joins "
                                 "them. Numbers are live row counts.")
st.html(flow_diagram(counts))

components.section("Table styles by layer", "What a table looks like at each step, where it is stored and how it is "
                                            "written.")
cards = [
    layer_card("Landing", "land", [
        ("Stored in", "data/raw (git-ignored) and s3://pistachio-project, versioned"),
        ("Shape", "The original file, never modified, plus a manifest.json"),
        ("Keys", "Download date or report month; file SHA-256"),
        ("Write", "Upload once; identical objects skip, changed ones fail"),
    ], '{"retrieved_on": "2026-11-23",\n "sha256": "b28e86dd…",\n "records_kept": …}'),
    layer_card("Bronze · raw", "bronze", [
        ("Stored in", "PostgreSQL (AWS RDS), schema raw"),
        ("Shape", "A snapshot table (one row per download) + row tables with one JSONB payload per source row"),
        ("Keys", "(snapshot_id, source_row)"),
        ("Write", "Append-only; a reload adds nothing, a changed row fails the load"),
    ], "raw.fao_trade_rows\n  snapshot_id  text\n  source_row   int\n  payload      jsonb"),
    layer_card("Silver · clean", "silver", [
        ("Stored in", "PostgreSQL, schema clean; CSV copy in data/clean"),
        ("Shape", "Typed, tidy: one row per natural key, units in the column name"),
        ("Keys", "Natural primary key, CHECK constraints, FK to the raw row"),
        ("Write", "Replace the whole snapshot in one transaction after checks pass"),
    ], "clean.fao_pistachio_trade\n  PK (snapshot_id, year, flow,\n      reporter, partner)\n"
       "  quantity_mt  CHECK (>= 0)\n  FK → raw.fao_trade_rows"),
    layer_card("Gold · serving", "gold", [
        ("Stored in", "PostgreSQL, schema serving"),
        ("Shape", "Dimension, facts at a stated grain, yearly aggregates, a feature table"),
        ("Keys", "UN M49 country code conforms all sources"),
        ("Write", "DROP + CREATE per table in build order, each in its own transaction"),
    ], "serving.trade_flows\n  exporter × importer × year\n  exporter_mt, importer_mt\n  best_mt, source_side"),
]
for column, card in zip(st.columns(4, gap="small"), cards):
    with column:
        st.html(card)

components.section("How each source is cleaned", "The rules in each dataset's clean step, and what the quality log "
                                                 "recorded on the last run.")
findings = loaders.quality_findings()
for tab, lane in zip(st.tabs([lane["name"] for lane in LANES]), LANES):
    with tab:
        steps_col, log_col = st.columns([3, 1.2], gap="large")
        with steps_col:
            st.html('<ol class="pst-steps">' + "".join(
                f"<li><strong>{escape(step)}</strong>{escape(text)}</li>" for step, text in CLEANING[lane["key"]])
                + "</ol>")
        with log_col:
            log = findings[findings.dataset == lane["key"]]
            checks = log.drop_duplicates(["phase", "table", "check"])
            issues = log[log.status != "pass"]
            st.html(
                '<div class="pst-card"><h4>Quality log</h4>'
                f'<div class="pst-kpi-value">{len(checks)}</div><p>checks run every clean</p>'
                f'<div class="pst-kpi-value">{issues.drop_duplicates(["phase", "table", "check"]).shape[0]}</div>'
                f'<p>found something to fix or flag, {int(issues.records.fillna(0).sum()):,} records in all</p>'
                f'<p class="pst-muted">data/quality/{lane["key"]}/quality_log.csv</p></div>')
st.page_link("views/data_explorer.py", label="Every finding, the serving decisions and the live checks →")

components.section("Lineage", "Generated from the SQL in sql/serving/, so it stays current. Pick a gold table to "
                              "trace it back to its sources.")
gold = [t for _, _, tables in GOLD_GROUPS for t in tables]
focus = st.selectbox("Trace a table", ["Whole pipeline"] + gold, format_func=lambda t: t)
st.graphviz_chart(lineage_dot(counts, None if focus == "Whole pipeline" else focus), width="stretch")

components.section("One command, six stages", "python -m src.pipeline runs them in order, stops at the first "
                                              "failure and is safe to rerun.")
st.html('<div class="pst-stages">' + "".join(
    f'<div class="pst-stage"><div class="pst-eyebrow">{i}. {escape(name)}</div><p>{escape(text)}</p>'
    f"<code>{escape(path).replace('/', '/<wbr>')}</code></div>" for i, (name, text, path) in enumerate(STAGES, start=1)) + "</div>")
st.code("python -m src.pipeline --dry-run                  # list the steps\n"
        "python -m src.pipeline                            # extract → ingestion → clean → serving → checks\n"
        "python -m src.pipeline --stages serving checks    # rebuild gold only", language="bash")

components.section("Engineering principles")
st.html('<div class="pst-principles">' + "".join(
    f'<div class="pst-card"><h4>{escape(title)}</h4><p>{escape(text)}</p></div>' for title, text in PRINCIPLES)
    + "</div>")
