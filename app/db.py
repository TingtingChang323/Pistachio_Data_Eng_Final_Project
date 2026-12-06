"""Live data access for the app: every read goes to PostgreSQL through psql, like the pipeline.

Connection settings come from the standard PG* environment variables (see README).
Results are cached for CACHE_SECONDS; the sidebar's Refresh button clears the cache.

Serving tables that have not been built yet on the server (for example right after a new
table is added to sql/serving/) are built on the fly in a temporary schema for each read,
from the same SQL file, so the app always shows every table. pipeline_status() reports
which tables are temporary so the page can say so.
"""

import io
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.serving.build import TABLES as SERVING_TABLES  # noqa: E402  (dependency order)

SERVING_SQL = REPO_ROOT / "sql" / "serving"
CACHE_SECONDS = 300
TEXT_COLUMNS = {"psd_geo_code", "report_month", "market_year", "crop_year", "snapshot_id"}


class DatabaseError(RuntimeError):
    pass


def run_psql(sql: str) -> str:
    """Run SQL with psql and return stdout; raise DatabaseError on any error."""
    env = {"PGDATABASE": "pistachio", **os.environ}
    result = subprocess.run(
        ["psql", "-X", "-q", "-w", "-v", "ON_ERROR_STOP=1"],
        input=sql, text=True, capture_output=True, env=env,
    )
    if result.returncode:
        raise DatabaseError(result.stderr.strip() or "PostgreSQL command failed")
    return result.stdout


def connection_label() -> str:
    env = {"PGDATABASE": "pistachio", **os.environ}
    host = env.get("PGHOST", "local socket")
    return f"{env.get('PGUSER', os.environ.get('USER', '?'))}@{host.split('.')[0]}/{env['PGDATABASE']}"


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def missing_serving_tables() -> tuple[str, ...]:
    """Serving tables listed in src/serving/build.py that do not exist on the server."""
    names = ",".join(f"'{t}'" for t in SERVING_TABLES)
    out = run_psql(f"\\pset tuples_only on\n\\pset format unaligned\n"
                   f"SELECT table_name FROM information_schema.tables "
                   f"WHERE table_schema = 'serving' AND table_name IN ({names});")
    present = set(out.split())
    return tuple(t for t in SERVING_TABLES if t not in present)


def _temp_prelude(missing: tuple[str, ...]) -> str:
    """SQL that builds each missing serving table in pg_temp, in dependency order."""
    if not missing:
        return ""
    pattern = re.compile(r"\bserving\.(" + "|".join(missing) + r")\b")
    parts = []
    for table in SERVING_TABLES:
        if table in missing:
            sql = (SERVING_SQL / f"{table}.sql").read_text(encoding="utf-8")
            parts.append(pattern.sub(r"pg_temp.\1", sql))
    return "SET client_min_messages = warning;\n" + "\n".join(parts) + "\n"


def _resolve(sql: str) -> str:
    """Point references to missing serving tables at their temporary build."""
    missing = missing_serving_tables()
    if not missing:
        return sql
    pattern = re.compile(r"\bserving\.(" + "|".join(missing) + r")\b")
    return _temp_prelude(missing) + pattern.sub(r"pg_temp.\1", sql)


def _frame(csv_text: str) -> pd.DataFrame:
    if not csv_text.strip():
        return pd.DataFrame()
    header = csv_text.split("\n", 1)[0].split(",")
    dtype = {c: str for c in header if "m49" in c or c in TEXT_COLUMNS}
    df = pd.read_csv(io.StringIO(csv_text), dtype=dtype)
    for column in df.columns:
        if df[column].dtype == object or str(df[column].dtype).startswith("str"):
            values = set(df[column].dropna().unique())
            if values and values <= {"t", "f"}:
                df[column] = df[column].map({"t": True, "f": False})
    return df


@st.cache_data(ttl=CACHE_SECONDS, show_spinner="Querying the database...")
def sql_frame(sql: str) -> pd.DataFrame:
    """Run one SELECT (no trailing semicolon) and return it as a DataFrame."""
    statement = sql.strip().rstrip(";")
    return _frame(run_psql(_resolve(f"COPY ({statement}) TO STDOUT WITH CSV HEADER;")))


def table(name: str, order_by: str | None = None) -> pd.DataFrame:
    """Every row of serving.<name>."""
    order = f" ORDER BY {order_by}" if order_by else ""
    return sql_frame(f"SELECT * FROM serving.{name}{order}")


def run_serving_checks() -> pd.DataFrame:
    """Run sql/serving/checks.sql live (read-only) and return one row per check."""
    checks = (SERVING_SQL / "checks.sql").read_text(encoding="utf-8")
    body = checks[checks.index("WITH"):checks.rindex(";")]
    return _frame(run_psql(_resolve(f"COPY ({body}) TO STDOUT WITH CSV HEADER;")))


def loaded_at() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
