"""Run PostgreSQL commands using psql and standard PG environment variables."""

import base64
import io
import json
import os
import subprocess

import pandas as pd

from src.common.settings import REPO_ROOT


def json_value(value):
    """Encode data as a SQL JSONB expression without interpolating raw text."""
    payload = base64.b64encode(json.dumps(value).encode("utf-8")).decode("ascii")
    return f"convert_from(decode('{payload}', 'base64'), 'UTF8')::jsonb"


def _environment():
    """PG* settings from the shell, with pistachio as the default database."""
    return {"PGDATABASE": "pistachio", **os.environ}


def connection_label():
    """Where psql connects, for display, e.g. 'team@pistachio-db/pistachio'."""
    env = _environment()
    host = env.get("PGHOST", "local socket").split(".")[0]
    return f"{env.get('PGUSER', env.get('USER', '?'))}@{host}/{env['PGDATABASE']}"


def _psql(sql, *options):
    """Run SQL through psql, stopping at the first error, and return stdout.

    psql runs from the repository root, so \\copy paths in SQL files are repository-relative.
    """
    result = subprocess.run(
        ["psql", "-X", "-q", "-w", "-v", "ON_ERROR_STOP=1", *options],
        input=sql, text=True, capture_output=True, env=_environment(), cwd=REPO_ROOT,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "PostgreSQL command failed")
    return result.stdout


def query(sql):
    """Execute SQL and return unaligned results, stopping at the first error."""
    return _psql(sql, "-At").strip()


def query_df(sql):
    """Run SQL and return the last statement's rows as a pandas DataFrame.

    M49 code columns (m49, *_m49) stay text to keep leading zeros; t/f become booleans.
    """
    text = _psql(sql, "--csv")
    if not text.strip():
        return pd.DataFrame()
    columns = pd.read_csv(io.StringIO(text), nrows=0).columns
    codes = {c: str for c in columns if c == "m49" or c.endswith("_m49")}
    return pd.read_csv(io.StringIO(text), dtype=codes, true_values=["t"], false_values=["f"])
