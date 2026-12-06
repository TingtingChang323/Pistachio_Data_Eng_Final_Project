# Pistachio Data Engineering

A pipeline that loads four pistachio market sources into PostgreSQL and serves them for
four research questions, with a web app to explore the results.

| Source | Content | Coverage |
| --- | --- | --- |
| ACP | US industry monthly inventory and shipment reports (PDF) | 2025-09 to 2026-10 |
| USDA PSD | Production, supply, and distribution by country | 2013/14 to 2025/26 |
| FAOSTAT trade | Bilateral in-shell pistachio trade | 2000 to 2024 |
| FAOSTAT prices | Producer (farm-gate) prices | 2011 to 2024 |

Data moves through medallion layers, one schema each: source files and manifests, then
`raw` (bronze, cells as printed), `clean` (silver, validated per source), and `serving`
(gold, joined on one country key and shaped for the questions).

| Question | Gold tables |
| --- | --- |
| Q1 Supply: did weak harvests lead to tighter global supplies? | `world_supply_year`, `supply_balance`, `us_inventory_monthly` |
| Q2 Demand: how have consumption and trade patterns changed? | `world_supply_year`, `importer_year`, `world_trade_year`, `us_shipments_monthly`, `us_export_destinations_monthly` |
| Q3 Markets and prices: how do trade volumes relate to unit values and producer prices? | `world_trade_year`, `exporter_year` |
| Q4 Prediction: can harvest, stocks, and export demand predict next-year producer prices? | `price_model_features` |

See the [serving data dictionary](docs/serving_data_dictionary.md) for the layers, every
gold table, and the checks, and [the web app guide](docs/web_app.md) for the app.

## Setup (macOS)

```bash
brew install postgresql@17
brew services start postgresql@17
export PATH="$(brew --prefix postgresql@17)/bin:$PATH"

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

export PGDATABASE=pistachio
# First-time setup only, if the database does not already exist:
# createdb "$PGDATABASE"
psql -X -v ON_ERROR_STOP=1 -f sql/acp.sql
psql -X -v ON_ERROR_STOP=1 -f sql/usda_psd.sql
psql -X -v ON_ERROR_STOP=1 -f sql/fao_trade.sql
psql -X -v ON_ERROR_STOP=1 -f sql/fao_prices.sql
```

For another PostgreSQL server, set `PGHOST`, `PGPORT`, `PGUSER`, and `PGDATABASE`. Use `~/.pgpass` for password authentication.

## Shared Database (AWS RDS)

The team shares one PostgreSQL 17 database on Amazon RDS. It holds
the `raw`, `clean`, and `serving` schemas. The pipeline runs as `postgres` and
writes all three. Teammates connect as `team`, which can read all three schemas,
create their own tables in `serving`, run the checks, and run the web app. Ask the database owner for the password.

1. Download the RDS certificate bundle once:

   ```bash
   mkdir -p ~/.postgresql
   curl -o ~/.postgresql/rds-global-bundle.pem https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
   ```

2. Store your password in `~/.pgpass` (replace `<user>` and `<password>`):

   ```bash
   echo "pistachio-db.cefceqasov05.us-east-1.rds.amazonaws.com:5432:pistachio:<user>:<password>" >> ~/.pgpass
   chmod 600 ~/.pgpass
   ```

3. Point `psql` and the pipeline at RDS in each terminal session (use `postgres`
   or `team` for `PGUSER`):

   ```bash
   export PGHOST="pistachio-db.cefceqasov05.us-east-1.rds.amazonaws.com"
   export PGPORT=5432
   export PGUSER=team
   export PGDATABASE=pistachio
   export PGSSLMODE=verify-full
   export PGSSLROOTCERT="$HOME/.postgresql/rds-global-bundle.pem"
   ```

4. Test the connection with `psql -c "select current_user;"`.

To switch back to a local database, run
`unset PGHOST PGPORT PGUSER PGSSLMODE PGSSLROOTCERT`.

## Run the Whole Pipeline

One command runs every dataset through extract, ingestion, and clean, then rebuilds the
serving tables and runs every check. It stops at the first failure and exits non-zero.
Every step reruns safely, so running it again after a fix is fine.

```bash
python -m src.pipeline --dry-run                       # list the steps
python -m src.pipeline                                 # run everything
python -m src.pipeline --stages serving checks         # rebuild gold only
python -m src.pipeline --datasets acp --acp-months 2026-10 --stages extract ingestion clean
```

- **Source files** Extract needs the raw files under `data/raw/` (ACP PDFs download on demand).
- **Permissions** Writing `raw`, `clean`, and the existing `serving` tables needs `postgres`, which owns them. `team` can run `--stages checks`.
- **Checks** The `checks` stage runs `sql/acp_checks.sql` and `sql/serving/checks.sql` and fails the run on any mismatch.
- **Options** `--setup` also creates the raw and clean tables; `--upload-s3` and `--export-csv` pass through to every extract and clean.
- **ACP months** Default is every month in `REPORT_URLS` in `src/acp/config.py`.

The per-dataset commands below run one stage at a time.

## Run ACP Dataset

Run from the repository root. Report months and their PDF links are listed in
`REPORT_URLS` in `src/acp/config.py`; add a line there for each new month.
Extract downloads the PDF to `data/raw/acp/YYYY-MM/` when it is missing.
The default month is `REPORT_MONTH` in the same file.

```bash
python -m src.acp.extract --report-month 2026-10 &&
python -m src.acp.ingestion --report-month 2026-10 &&
python -m src.acp.clean --report-month 2026-10
```

- **CSV export** Add `--export-csv` to the clean command.
- **Several months** Run the three commands for each month in order. The loop stops at the first failure.

  ```bash
  for month in 2025-09 2025-10 2025-11; do
    python -m src.acp.extract --report-month "$month" --upload-s3 &&
    python -m src.acp.ingestion --report-month "$month" &&
    python -m src.acp.clean --report-month "$month" --export-csv || break
  done
  ```

- **Cross-report checks** After loading, run `psql -X -v ON_ERROR_STOP=1 -f sql/acp_checks.sql`.

See the [ACP data dictionary](docs/acp_data_dictionary.md).

## Run USDA PSD Dataset

Run from the repository root. The default download date is `2026-11-22`.

```bash
python -m src.usda_psd.extract &&
python -m src.usda_psd.ingestion &&
python -m src.usda_psd.clean
```

- **Other dates** Put `psd.xls` in `data/raw/usda_psd/YYYY-MM-DD/` and pass `--retrieved-on YYYY-MM-DD` to each command.
- **CSV export** Add `--export-csv` to the clean command.

See the [USDA PSD data dictionary](docs/usda_psd_data_dictionary.md).

## Run FAOSTAT Trade Dataset

Run from the repository root. The default download date is `2026-11-23`.
Keep the archive zipped. Extract scans the 8.5 GB CSV inside it in about a minute.

```bash
python -m src.fao_trade.extract &&
python -m src.fao_trade.ingestion &&
python -m src.fao_trade.clean
```

- **Other dates** Put the zip in `data/raw/fao_trade/YYYY-MM-DD/` and pass `--retrieved-on YYYY-MM-DD` to each command.
- **CSV export** Add `--export-csv` to the clean command.

See the [FAOSTAT trade data dictionary](docs/fao_trade_data_dictionary.md).

## Run FAOSTAT Producer Prices Dataset

Run from the repository root. The default download date is `2026-11-23`.

```bash
python -m src.fao_prices.extract &&
python -m src.fao_prices.ingestion &&
python -m src.fao_prices.clean
```

- **Other dates** Put the CSV in `data/raw/fao_prices/YYYY-MM-DD/`, pass its path to extract, and pass `--retrieved-on YYYY-MM-DD` to each command.
- **CSV export** Add `--export-csv` to the clean command.

See the [FAOSTAT producer prices data dictionary](docs/fao_prices_data_dictionary.md).

## Build Serving Tables

Run after the four datasets are loaded. Each table in the `serving` schema is
defined in `sql/serving/<table>.sql`, whose header states its grain, units, and
rules. The build runs the files in dependency order, one transaction each, and
stops at the first failure. Rebuilding needs `postgres`, which owns the tables.
The [serving data dictionary](docs/serving_data_dictionary.md) describes every table and check.

```bash
python -m src.serving.build                              # every table
python -m src.serving.build supply_balance               # one or more tables
psql -X -v ON_ERROR_STOP=1 -f sql/serving/checks.sql     # every check should pass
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

## Explore the Data (Web App)

A Streamlit app reads the serving tables live: one page per research question (Q1-Q4),
downloadable reports recomputed from the current data, and a pipeline status page that
shows each layer's tables and runs the checks.

```bash
python -m pip install -r requirements.txt
streamlit run app/streamlit_app.py        # opens http://localhost:8501
```

- **Connection** Set the same `PG*` variables as for the pipeline; `team` is enough. `psql` must be on the `PATH`.
- **Freshness** Queries are cached for five minutes; **Refresh data** in the sidebar reloads.
- **Unpublished tables** A serving table defined in `sql/serving/` but not yet built on the
  server is built in a temporary schema for each read, and the sidebar says so.
- **Pages** Overview; Q1 Supply; Q2 Demand & trade; Q3 Markets & prices; Q4 Price prediction
  (live backtest against the historical-price baseline); Live reports (Markdown or HTML
  download); Pipeline status (row counts per layer, checks on demand).

See [the web app guide](docs/web_app.md).

## Optional S3 Upload

Set your AWS profile once per terminal session.

```bash
export AWS_PROFILE=pistachio
```

Add `--upload-s3` to any dataset's extract command. Reruns skip identical
objects and fail if an existing key contains different content.

To check bucket versioning, run
`aws s3api get-bucket-versioning --bucket pistachio-project --region us-east-1`.

## Layout

```text
Pistachio_Data_Eng_Final_Project/
├── .gitignore
├── README.md
├── requirements.txt
├── docs/
│   ├── acp_data_dictionary.md
│   ├── usda_psd_data_dictionary.md
│   ├── fao_trade_data_dictionary.md
│   ├── fao_prices_data_dictionary.md
│   ├── serving_data_dictionary.md   # layers, gold tables, checks
│   └── web_app.md                   # the Streamlit app
├── sql/
│   ├── acp.sql
│   ├── acp_checks.sql
│   ├── usda_psd.sql
│   ├── fao_trade.sql
│   ├── fao_prices.sql
│   └── serving/         # One file per serving table (11), plus checks.sql
├── app/                 # Streamlit app (read-only)
│   ├── streamlit_app.py     # entry point: navigation and sidebar
│   ├── db.py                # live queries through psql, cache, unpublished-table builds
│   ├── analysis.py          # Q1-Q3 findings
│   ├── model.py             # Q4 models and backtest
│   ├── report.py            # report builder (Markdown, HTML)
│   ├── charts.py            # chart helpers and palette
│   └── views/               # one file per page
├── src/
│   ├── common/          # Shared by every dataset
│   │   ├── settings.py      # REPO_ROOT, S3 bucket and region
│   │   ├── database.py      # psql query and JSONB helpers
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
│   └── serving/
│       └── build.py         # rebuild the serving tables from sql/serving/
└── data/          # Local data
    ├── raw/
    │   ├── acp/
    │   ├── usda_psd/2026-11-22/psd.xls
    │   ├── fao_trade/2026-11-23/Trade_DetailedTradeMatrix_E_All_Data_(Normalized).zip
    │   └── fao_prices/2026-11-23/FAOSTAT_data_en_11-23-2026.csv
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

The JSONL files are from the earlier workflow. The current loader writes raw
records directly to PostgreSQL. Clean CSV exports are optional.
