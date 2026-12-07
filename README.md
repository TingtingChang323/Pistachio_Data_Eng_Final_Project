# Pistachio Data Engineering

## Quick Start

1. [Set up](#setup-macos) PostgreSQL and the Python environment.
2. Connect to the [shared database](#shared-database-aws-rds), or load your own with [the pipeline](#run-the-whole-pipeline).
3. [Open the web app](#explore-the-data-web-app).

## Setup (macOS)

```bash
brew install postgresql@17
brew services start postgresql@17
export PATH="$(brew --prefix postgresql@17)/bin:$PATH"

conda env create -f environment.yml      # Python 3.12 + requirements.txt
conda activate pistachio

export PGDATABASE=pistachio
# createdb "$PGDATABASE"                 # first time only
psql -X -v ON_ERROR_STOP=1 -f sql/raw_clean/acp.sql
psql -X -v ON_ERROR_STOP=1 -f sql/raw_clean/usda_psd.sql
psql -X -v ON_ERROR_STOP=1 -f sql/raw_clean/fao_trade.sql
psql -X -v ON_ERROR_STOP=1 -f sql/raw_clean/fao_prices.sql
```

Another server: set `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE` in `.env` or the shell, and keep passwords in `~/.pgpass`.

## Shared Database (AWS RDS)

Teammates read as `team` (password from the database owner); the pipeline writes as `postgres`.
Run this once; it creates `.env`, downloads the RDS certificate, saves the password in `~/.pgpass` and tests the connection.

```bash
scripts/setup_db.sh                  # as team
scripts/setup_db.sh postgres         # as postgres, to write raw and clean tables
python -m src.common.database        # test the connection at any time
```

- **Settings** The app and pipeline read `.env` (git-ignored, from [.env.example](.env.example)) from any terminal or IDE; nothing to export.
- **Order** Exported `PG*` variables override `.env`; delete `.env` to use a local server.
- **psql** Run `set -a; source .env; set +a` first so plain `psql` uses the same settings.
- **"no password supplied"** psql found no password for that host and user: rerun `scripts/setup_db.sh`, or check the `~/.pgpass` line (`chmod 600`).

## Run the Whole Pipeline

Extract, ingestion, clean, serving and checks in one command; stops at the first failure and is safe to rerun.

```bash
python -m src.pipeline --dry-run                       # list the steps
python -m src.pipeline                                 # run everything
python -m src.pipeline --stages serving checks         # rebuild gold only (works as `team`)
python -m src.pipeline --datasets acp --acp-months 2026-10 --stages extract ingestion clean
```

- **Source files** Not in git; download from S3 ([data/raw/README.md](data/raw/README.md)).
- **Permissions** Writing `raw` and `clean` needs `postgres`.
- **Options** `--setup` creates the raw and clean tables; `--upload-s3` and `--export-csv` pass through.
- **ACP months** Default: every month in `REPORT_URLS` (`src/acp/config.py`).

## Run One Dataset

Each dataset runs extract, ingestion and clean from the repository root; add `--export-csv` to clean for a CSV.

```bash
python -m src.usda_psd.extract && python -m src.usda_psd.ingestion && python -m src.usda_psd.clean
python -m src.fao_trade.extract && python -m src.fao_trade.ingestion && python -m src.fao_trade.clean
python -m src.fao_prices.extract && python -m src.fao_prices.ingestion && python -m src.fao_prices.clean

for month in 2025-09 2025-10 2025-11; do                 # ACP, one month at a time
  python -m src.acp.extract --report-month "$month" &&
  python -m src.acp.ingestion --report-month "$month" &&
  python -m src.acp.clean --report-month "$month" || break
done
psql -X -v ON_ERROR_STOP=1 -f sql/quality_checks/acp_checks.sql   # ACP cross-report checks
```

| Dataset | Default download | Other dates | Data dictionary |
| --- | --- | --- | --- |
| ACP | Months in `REPORT_URLS`; extract downloads missing PDFs | `--report-month YYYY-MM` | [acp](docs/acp_data_dictionary.md) |
| USDA PSD | 2026-11-22 | `psd.xls` in `data/raw/usda_psd/YYYY-MM-DD/`, `--retrieved-on` | [usda_psd](docs/usda_psd_data_dictionary.md) |
| FAOSTAT trade | 2026-11-23 (keep the zip; extract scans it in ~1 min) | zip in `data/raw/fao_trade/YYYY-MM-DD/`, `--retrieved-on` | [fao_trade](docs/fao_trade_data_dictionary.md) |
| FAOSTAT prices | 2026-11-23 | CSV path to extract, `--retrieved-on` | [fao_prices](docs/fao_prices_data_dictionary.md) |

## Build Serving Tables

Run after the four datasets load; each `sql/serving/<table>.sql` header states its grain, units and rules.

```bash
python -m src.serving.build                              # every table
python -m src.serving.build supply_balance               # one or more tables
psql -X -v ON_ERROR_STOP=1 -f sql/quality_checks/serving_checks.sql     # every check should pass
```

| Table | Grain | Source |
| --- | --- | --- |
| `serving.dim_country` | Country (UN M49), with PSD code, ACP name, EU-27 flag, role, analysis group | FAO, PSD, ACP |
| `serving.supply_balance` | PSD geography × market year, metric tons in-shell basis | USDA PSD |
| `serving.trade_flows` | Exporter × importer × calendar year, in-shell, both reported sides and a best estimate | FAO trade |
| `serving.exporter_year` | Exporter × calendar year, totals, unit value, producer share, producer price | FAO trade, FAO prices |
| `serving.us_shipments_monthly` | Report month × monthly/YTD × domestic/export × product form, pounds and metric tons | ACP |
| `serving.us_export_destinations_monthly` | Report month × destination × product form, mapped to M49 | ACP |
| `serving.us_inventory_monthly` | Report month × inventory item × product form | ACP |
| `serving.world_supply_year` | Market year: world balance, stocks-to-use, high/low production group (Q1, Q2) | supply_balance |
| `serving.importer_year` | Importer × calendar year: imports, share, rank, suppliers (Q2) | trade_flows |
| `serving.world_trade_year` | Calendar year: trade volume, unit values, concentration, producer prices (Q2, Q3) | exporter_year, importer_year |
| `serving.price_model_features` | Producer × feature year: supply, stocks, exports in t; producer price in t + 1 (Q4) | supply_balance, exporter_year, FAO prices |
| `serving.market_events` | Outside event (weather, trade policy, consumer trend) × year, with its source (Q1-Q3) | `data/external/market_events.csv` |

## Explore the Data (Web App)

A Streamlit app with one page per question (Q1-Q4), a downloadable live report and, under **Data engineering**, a pipeline architecture page (sources, cleaning rules, bronze/silver/gold tables, live lineage) and a data explorer.

```bash
conda activate pistachio
streamlit run app/streamlit_app.py        # opens http://localhost:8501
python -m unittest discover tests         # analysis rules, no database needed
```

- **Connection** Same `.env` / `PG*` settings as the pipeline; `team` is enough. The sidebar shows where it connects.
- **Freshness** Cached for five minutes; **Refresh data** in the sidebar reloads.
- **Missing tables** Listed in the sidebar; build them with `python -m src.pipeline --stages serving checks`.

## Optional S3 Upload

Add `--upload-s3` to any extract; identical objects are skipped, changed ones fail.

```bash
export AWS_PROFILE=pistachio                                                          # once per session
aws s3api get-bucket-versioning --bucket pistachio-project --region us-east-1        # check versioning
```

## Layout

```text
Pistachio_Data_Eng_Final_Project/
├── .gitignore
├── .env.example         # database connection; copy to .env (scripts/setup_db.sh does)
├── README.md
├── environment.yml      # conda env `pistachio` (Python 3.12)
├── requirements.txt
├── docs/
│   ├── acp_data_dictionary.md
│   ├── usda_psd_data_dictionary.md
│   ├── fao_trade_data_dictionary.md
│   └── fao_prices_data_dictionary.md
├── sql/
│   ├── raw_clean/           # Raw and clean tables, one file per dataset (pipeline stage: setup)
│   ├── serving/             # One file per serving table (stage: serving)
│   ├── quality_checks/      # acp_checks.sql, serving_checks.sql (stage: checks)
│   └── pipeline_metadata/   # Coverage, snapshots, row counts for the app and report
├── .streamlit/config.toml   # app theme: pistachio colors and fonts
├── app/                 # Streamlit app (display only)
│   ├── streamlit_app.py     # entry point: navigation and sidebar
│   ├── db.py                # cached reads, serving-table check, live data checks
│   ├── charts.py            # Altair chart helpers and colors
│   ├── components.py        # page sections shared by the Q1-Q4 views
│   ├── theme.py, style.css  # page styling, photo banners and their credits
│   ├── assets/              # banner photos (public domain / CC) and icons
│   └── views/               # overview, q1-q4 pages, reports, pipeline architecture, data explorer
├── src/
│   ├── common/          # Shared by every dataset
│   │   ├── settings.py      # REPO_ROOT, S3 bucket and region
│   │   ├── database.py      # psql query, DataFrame and JSONB helpers; reads .env
│   │   ├── s3.py            # Upload or verify a raw object
│   │   ├── files.py         # Atomic manifest writes
│   │   └── quality_log.py   # Findings log for download-dated sources
│   ├── pipeline.py      # Run every stage with one command
│   ├── acp/             # Each dataset has the same four modules:
│   │   ├── config.py        # paths and defaults
│   │   ├── extract.py       # register the source file and write its manifest
│   │   ├── ingestion.py     # load source cells into raw tables
│   │   └── clean.py         # validate, publish clean tables, log quality
│   ├── usda_psd/
│   ├── fao_trade/
│   ├── fao_prices/
│   ├── serving/
│   │   ├── build.py         # rebuild the serving tables from sql/serving/
│   │   └── lineage.py       # which tables feed which, read from sql/serving/ (architecture page)
│   └── analysis/        # Q1-Q4 results from the serving tables (pandas, no Streamlit)
│       ├── loaders.py       # the only module that reads the database
│       ├── summary.py       # Summary (headline, KPIs, key insights, limitations, sources) and formatters
│       ├── q1_supply.py … q4_prediction.py
│       ├── figures.py       # key charts shared by the app and the report
│       ├── palette.py       # pistachio color palette
│       └── report.py        # downloadable Markdown / HTML report
├── scripts/
│   └── setup_db.sh      # one-time shared-database setup
├── tests/
│   ├── test_analysis.py # rules behind the Q1-Q4 answers (unittest)
│   ├── test_database.py # .env parsing and connection error messages
│   └── test_lineage.py  # lineage read from sql/serving/ matches the build order
└── data/
    ├── raw/             # Not in git: source files are in S3 (see raw/README.md)
    ├── external/
    │   └── market_events.csv  # outside events with sources, loaded into serving.market_events
    ├── extract/
    │   ├── acp/
    │   ├── usda_psd/2026-11-22/manifest.json
    │   ├── fao_trade/2026-11-23/manifest.json, pistachio_rows.csv, code lists
    │   └── fao_prices/2026-11-23/manifest.json
    ├── clean/
    │   ├── acp/
    │   ├── usda_psd/2026-11-22/pistachio_psd.csv
    │   ├── fao_trade/2026-11-23/fao_pistachio_trade.csv
    │   └── fao_prices/2026-11-23/fao_pistachio_producer_prices.csv
    └── quality/
        ├── acp/quality_log.csv
        ├── usda_psd/quality_log.csv
        ├── fao_trade/quality_log.csv
        └── fao_prices/quality_log.csv
```

JSONL files are from the earlier workflow; the loader now writes raw records straight to PostgreSQL.
