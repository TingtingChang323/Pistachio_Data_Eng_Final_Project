"""Read serving tables and sql/pipeline_metadata/ results as DataFrames.

Reads go through query_df by default. The app calls use_reader() to swap in a cached
reader, so every page shares one cache without this package depending on Streamlit.
"""

from collections.abc import Callable

import pandas as pd

from src.common.database import query_df
from src.common.settings import REPO_ROOT

METADATA_DIR = REPO_ROOT / "sql" / "pipeline_metadata"

SHORT_NAMES = {
    "United States of America": "United States",
    "Iran (Islamic Republic of)": "Iran",
    "China, mainland": "China",
    "China, Hong Kong SAR": "Hong Kong",
    "Syrian Arab Republic": "Syria",
    "Viet Nam": "Vietnam",
    "Russian Federation": "Russia",
    "United Kingdom of Great Britain and Northern Ireland": "United Kingdom",
    "Republic of Korea": "South Korea",
    "Netherlands (Kingdom of the)": "Netherlands",
}

_read_sql: Callable[[str], pd.DataFrame] = query_df


def use_reader(reader: Callable[[str], pd.DataFrame]) -> None:
    """Route every read through reader (e.g. a cached query_df)."""
    global _read_sql
    _read_sql = reader


def short(name: str) -> str:
    """Display name for a FAOSTAT country name."""
    return SHORT_NAMES.get(name, name)


def read_sql(sql: str) -> pd.DataFrame:
    return _read_sql(sql)


def read_metadata(name: str) -> pd.DataFrame:
    """Run sql/pipeline_metadata/<name>.sql."""
    return read_sql((METADATA_DIR / f"{name}.sql").read_text(encoding="utf-8"))


def table(name: str, order_by: str | None = None) -> pd.DataFrame:
    """Every row of serving.<name>."""
    order = f" ORDER BY {order_by}" if order_by else ""
    return read_sql(f"SELECT * FROM serving.{name}{order}")


def world_supply(start: int | None = None, end: int | None = None) -> pd.DataFrame:
    ws = table("world_supply_year", "market_year_start").copy()
    ws["label"] = ws.market_year_start.astype(int).map(lambda y: f"{y}/{str(y + 1)[2:]}")
    ws["group_label"] = ws.production_group.map({"high": "High production", "low": "Low production"})
    if start is not None:
        ws = ws[(ws.market_year_start >= start) & (ws.market_year_start <= end)]
    return ws


def world_trade() -> pd.DataFrame:
    return table("world_trade_year", "year")


def exporter_year() -> pd.DataFrame:
    ex = table("exporter_year", "year").copy()
    ex["name"] = ex.country_name.map(short)
    return ex


def importer_year() -> pd.DataFrame:
    im = table("importer_year", "year").copy()
    im["name"] = im.country_name.map(short)
    return im


def price_model_features() -> pd.DataFrame:
    return table("price_model_features", "m49, feature_year")


def us_shipments() -> pd.DataFrame:
    return table("us_shipments_monthly", "report_month")


def us_export_destinations() -> pd.DataFrame:
    return table("us_export_destinations_monthly", "report_month")
