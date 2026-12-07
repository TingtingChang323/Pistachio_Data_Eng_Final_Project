"""Table lineage for the pipeline architecture page: which tables feed which.

Bronze to silver is fixed by each dataset's clean.py (and the foreign keys in sql/raw_clean/).
Silver and bronze to gold are read from sql/serving/<table>.sql, so the diagram follows the SQL as it changes.
References to raw.*_snapshots are left out: serving uses them only to pick the latest download.
"""

import re

from src.serving.build import SQL_DIR, TABLES

# Silver table -> the bronze tables its clean step reads.
CLEAN_SOURCES = {
    "clean.acp_inventory": ["raw.acp_reports", "raw.acp_inventory"],
    "clean.acp_shipments": ["raw.acp_reports", "raw.acp_shipments"],
    "clean.acp_export_destinations": ["raw.acp_reports", "raw.acp_export_destinations"],
    "clean.usda_psd_pistachios": ["raw.usda_psd_snapshots", "raw.usda_psd_rows"],
    "clean.fao_pistachio_trade": ["raw.fao_trade_snapshots", "raw.fao_trade_rows", "raw.fao_trade_code_lists"],
    "clean.fao_pistachio_producer_prices": ["raw.fao_prices_snapshots", "raw.fao_prices_rows"],
}
# Gold tables loaded from a file rather than from other tables.
FILE_SOURCES = {"serving.market_events": "data/external/market_events.csv"}

TABLE_REFERENCE = re.compile(r"\b(raw|clean|serving)\.([a-z_][a-z0-9_]*)\b")
LINE_COMMENT = re.compile(r"--[^\n]*")


def sql_sources(sql: str, table: str) -> list[str]:
    """Tables a serving SQL file reads, in first-mention order, without comments, itself or snapshots."""
    found = []
    for schema, name in TABLE_REFERENCE.findall(LINE_COMMENT.sub("", sql)):
        ref = f"{schema}.{name}"
        if ref != table and not name.endswith("_snapshots") and ref not in found:
            found.append(ref)
    return found


def serving_sources() -> dict[str, list[str]]:
    """Gold table -> the silver and gold tables its SQL file reads, in build order."""
    return {f"serving.{t}": sql_sources((SQL_DIR / f"{t}.sql").read_text(encoding="utf-8"), f"serving.{t}")
            for t in TABLES}


def edges() -> list[tuple[str, str]]:
    """Every (upstream, downstream) pair, bronze to silver then silver/gold to gold."""
    pairs = [(src, dst) for dst, srcs in CLEAN_SOURCES.items() for src in srcs]
    pairs += [(src, dst) for dst, srcs in serving_sources().items() for src in srcs]
    return pairs
