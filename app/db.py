"""Database access for the app: cached reads, a serving-table check, and the live data checks.

All reads go through src.analysis.loaders. Importing this module routes them through
Streamlit's cache, so pages share results for CACHE_SECONDS; Refresh data clears it.
"""

from datetime import datetime

import pandas as pd
import streamlit as st

from src.analysis import loaders
from src.common.database import query, query_df
from src.common.settings import REPO_ROOT
from src.serving.build import TABLES as SERVING_TABLES

CACHE_SECONDS = 300
CHECKS_SQL = REPO_ROOT / "sql" / "quality_checks" / "serving_checks.sql"

loaders.use_reader(st.cache_data(ttl=CACHE_SECONDS, show_spinner="Querying the database...")(query_df))


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def missing_serving_tables() -> list[str]:
    """Serving tables listed in src/serving/build.py that are not built on the server."""
    names = ", ".join(f"'{t}'" for t in SERVING_TABLES)
    present = query(f"SELECT table_name FROM information_schema.tables "
                    f"WHERE table_schema = 'serving' AND table_name IN ({names});").split()
    return [t for t in SERVING_TABLES if t not in present]


def run_serving_checks() -> pd.DataFrame:
    """Run sql/quality_checks/serving_checks.sql (read-only, never cached): one row per check."""
    return query_df(CHECKS_SQL.read_text(encoding="utf-8"))


def loaded_at() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
