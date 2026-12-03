# Pistachio Data Engineering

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
writes `raw` and `clean`. Teammates connect as `team`, which can read all three
schemas and create tables in `serving`. Ask the database owner for the password.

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

## Run ACP Dataset

Run from the repository root. Report months and their PDF links are listed in
`REPORT_URLS` in `src/acp/config.py`; add a line there for each new month.
The runner downloads any missing PDF to `data/raw/acp/YYYY-MM/`, then runs
extract, ingestion, and clean for each month in order, stopping at the first failure.

```bash
python -m src.acp.run_months 2026-10 --upload-s3   # one or more months
python -m src.acp.run_months --all --upload-s3     # every month in REPORT_URLS
psql -X -v ON_ERROR_STOP=1 -f sql/acp_checks.sql   # cross-report checks
```

To run a single step by hand, use `python -m src.acp.extract|ingestion|clean`
with the PDF path or report month, as `run_months` does.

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
│   └── fao_prices_data_dictionary.md
├── sql/
│   ├── acp.sql
│   ├── usda_psd.sql
│   ├── fao_trade.sql
│   └── fao_prices.sql
├── src/
│   ├── acp/
│   │   ├── extract.py
│   │   ├── ingestion.py
│   │   ├── clean.py
│   │   ├── config.py
│   │   ├── quality_log.py
│   │   ├── s3_upload.py
│   │   └── database.py
│   ├── usda_psd/
│   ├── fao_trade/
│   └── fao_prices/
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
