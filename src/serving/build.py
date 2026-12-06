"""Rebuild the serving tables from the clean tables.

Each table is defined in sql/serving/<table>.sql. Tables are built in TABLES order,
because later tables join earlier ones, and each file runs in its own transaction:
a failing file leaves its previous table in place and stops the build.

    python -m src.serving.build                     # every table
    python -m src.serving.build supply_balance      # one or more tables
    psql -X -v ON_ERROR_STOP=1 -f sql/quality_checks/serving_checks.sql
"""

import argparse
import sys

from src.common.database import query
from src.common.settings import REPO_ROOT

SQL_DIR = REPO_ROOT / "sql" / "serving"
TABLES = (
    "dim_country",
    "supply_balance",
    "trade_flows",
    "exporter_year",
    "us_shipments_monthly",
    "us_export_destinations_monthly",
    "us_inventory_monthly",
    "world_supply_year",
    "importer_year",
    "world_trade_year",
    "price_model_features",
    "market_events",
)


def build(table: str) -> None:
    """Run one table's SQL file in a single transaction."""
    sql = (SQL_DIR / f"{table}.sql").read_text(encoding="utf-8")
    query(f"BEGIN;\nCREATE SCHEMA IF NOT EXISTS serving;\n{sql}\nCOMMIT;")
    rows = query(f"SELECT count(*) FROM serving.{table};")
    print(f"serving.{table}: {rows} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tables", nargs="*", metavar="TABLE",
                        help=f"Tables to rebuild, default all: {', '.join(TABLES)}")
    args = parser.parse_args()
    unknown = sorted(set(args.tables) - set(TABLES))
    if unknown:
        parser.error(f"Unknown table: {', '.join(unknown)}. Choose from {', '.join(TABLES)}.")

    selected = [table for table in TABLES if table in args.tables] if args.tables else TABLES
    for table in selected:
        try:
            build(table)
        except RuntimeError as error:
            sys.exit(f"serving.{table} failed: {error}")


if __name__ == "__main__":
    main()
