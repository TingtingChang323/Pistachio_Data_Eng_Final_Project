"""Run PostgreSQL commands using psql and standard PG environment variables.

Connection settings come from the shell's PG* variables, then from the git-ignored .env at the
repository root (copy .env.example), then default to database `pistachio`. The .env file means
the app and pipeline find the shared database from any terminal or IDE, without exporting
variables first. Check the connection with:

    python -m src.common.database
"""

import base64
import io
import json
import os
import subprocess
import sys

import pandas as pd

from src.common.settings import REPO_ROOT

ENV_FILE = REPO_ROOT / ".env"
SETUP_HINT = "Run scripts/setup_db.sh once, or see 'Shared Database' in the README."


def json_value(value):
    """Encode data as a SQL JSONB expression without interpolating raw text."""
    payload = base64.b64encode(json.dumps(value).encode("utf-8")).decode("ascii")
    return f"convert_from(decode('{payload}', 'base64'), 'UTF8')::jsonb"


def read_env_file(path=ENV_FILE):
    """KEY=VALUE pairs from a .env file; blank lines and # comments are skipped.

    Values may be quoted, and ~ and $VARS are expanded, e.g. PGSSLROOTCERT=~/.postgresql/x.pem.
    """
    if not path.is_file():
        return {}
    settings = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        settings[key.strip()] = os.path.expanduser(os.path.expandvars(value))
    return settings


def environment():
    """Environment for psql: the shell's variables win over .env, which wins over the defaults."""
    return {"PGDATABASE": "pistachio", **read_env_file(), **os.environ}


def connection_label():
    """Where psql connects, for display, e.g. 'team@pistachio-db/pistachio'."""
    env = environment()
    host = env.get("PGHOST", "local socket").split(".")[0]
    return f"{env.get('PGUSER', env.get('USER', '?'))}@{host}/{env['PGDATABASE']}"


def _explain(stderr):
    """psql's error, plus what to do about the connection problems teammates hit most."""
    env = environment()
    target = f"{connection_label()} (port {env.get('PGPORT', '5432')})"
    if "no password supplied" in stderr or "password authentication failed" in stderr:
        if "PGHOST" not in env:
            hint = (f"No PGHOST is set, so psql tried the PostgreSQL server on this machine. To use "
                    f"the shared database, create .env from .env.example. {SETUP_HINT}")
        else:
            hint = (f"No password matched {target}. Add a ~/.pgpass line "
                    f"'{env['PGHOST']}:{env.get('PGPORT', '5432')}:{env['PGDATABASE']}:"
                    f"{env.get('PGUSER', '<user>')}:<password>' (chmod 600) or set PGPASSWORD in .env. "
                    f"{SETUP_HINT}")
        return f"{stderr}\n\n{hint}"
    if "root certificate file" in stderr:
        return f"{stderr}\n\nDownload the RDS certificate bundle. {SETUP_HINT}"
    return stderr


def _psql(sql, *options):
    """Run SQL through psql, stopping at the first error, and return stdout.

    psql runs from the repository root, so \\copy paths in SQL files are repository-relative.
    """
    try:
        result = subprocess.run(
            ["psql", "-X", "-q", "-w", "-v", "ON_ERROR_STOP=1", *options],
            input=sql, text=True, capture_output=True, env=environment(), cwd=REPO_ROOT,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "The `psql` command is not installed or is not on PATH. Install PostgreSQL 17 "
            "(`brew install postgresql@17` on macOS), then run scripts/setup_db.sh."
        ) from error
    if result.returncode:
        raise RuntimeError(_explain(result.stderr.strip()) or "PostgreSQL command failed")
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


if __name__ == "__main__":
    print(f"Connecting to {connection_label()} ...")
    try:
        print(f"OK, connected as {query('SELECT current_user;')}")
    except RuntimeError as error:
        sys.exit(f"Connection failed:\n{error}")
