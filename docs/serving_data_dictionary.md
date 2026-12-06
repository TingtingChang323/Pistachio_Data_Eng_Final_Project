# Serving layer (gold) and pipeline architecture

The pipeline follows a medallion layout in one PostgreSQL database. Each layer is a schema,
and each step can be rerun safely.

| Layer | Where | Written by | What it holds |
| --- | --- | --- | --- |
| Landing | `data/raw/<dataset>/`, S3 `raw/<dataset>/` | `extract.py` | Original source files, never changed, with a `manifest.json` (SHA-256, size, retrieval date) |
| Bronze | `raw` schema | `ingestion.py` | Source cells as printed, keyed by snapshot or report month and source row |
| Silver | `clean` schema | `clean.py` | Validated, typed, pistachio-only tables, one family per source; findings in `data/quality/<dataset>/quality_log.csv` |
| Gold | `serving` schema | `src/serving/build.py` | Tables that join sources on one country key and are shaped for the research questions |

`python -m src.pipeline` runs every layer in order and then the checks (see the README).
The source dictionaries describe landing, bronze, and silver:
[ACP](acp_data_dictionary.md), [USDA PSD](usda_psd_data_dictionary.md),
[FAOSTAT trade](fao_trade_data_dictionary.md), [FAOSTAT producer prices](fao_prices_data_dictionary.md).

## Building

Each gold table is defined by one file, `sql/serving/<table>.sql`. Its header comment is the
authoritative definition of grain, units, and rules; this page summarizes them. The build
drops and recreates each table in its own transaction, in the order listed in `TABLES` in
`src/serving/build.py`, because later tables read earlier ones. A failing file leaves its
previous table in place and stops the build. Gold tables read only the latest snapshot of
each download-dated source.

The tables are owned by `postgres`, so rebuilding them needs that user. The `team` user can
read every schema, run the checks, and create its own tables in `serving`.

## Research questions

| Question | Gold tables | App page |
| --- | --- | --- |
| Q1 Supply: did weak harvests lead to tighter global supplies? (2013/14-2025/26, US context from ACP) | `world_supply_year`, `supply_balance`, `us_inventory_monthly` | Q1 · Supply |
| Q2 Demand: how have consumption and trade patterns changed? | `world_supply_year`, `supply_balance`, `importer_year`, `world_trade_year`, `trade_flows`, `us_shipments_monthly`, `us_export_destinations_monthly` | Q2 · Demand & trade |
| Q3 Markets and prices: how do trade volumes relate to unit values and producer prices? (2000-2024) | `world_trade_year`, `exporter_year` | Q3 · Markets & prices |
| Q4 Prediction: can harvest, ending stocks, and export demand predict next-year producer prices? (2013-2024) | `price_model_features` | Q4 · Price prediction |

## Tables

Units throughout: metric tons (in-shell for PSD and FAO; product weight for ACP), thousand
US dollars for trade values, US dollars per kg for prices and unit values.

### Conformed dimension

| Table | Grain and key | Notes |
| --- | --- | --- |
| `dim_country` | One row per country; key `m49` (UN M49 code) | Maps PSD two-letter codes (`psd_geo_code`) and ACP printed names (`acp_name`) to M49. `role` is `producer`, `reexporter`, or `other`; `analysis_group` folds EU-27 members into European Union and mainland China, Hong Kong, and Macao into Greater China. PSD's European Union region (E4) has no M49 code. |

### Source-level tables

| Table | Grain and key | Source | Notes |
| --- | --- | --- | --- |
| `supply_balance` | PSD geography × market year; key (`psd_geo_code`, `market_year`) | USDA PSD | Beginning stocks + production + imports = total supply = exports + domestic consumption + ending stocks. `aligned_calendar_year` = market year start + 1. EU member rows other than E4 are all zero; never add them to E4. No World row. |
| `trade_flows` | Exporter × importer × calendar year; key (`year`, `exporter_m49`, `importer_m49`) | FAOSTAT trade | Keeps both reported sides. `best_*` uses the exporter's figures when it reported any exports that year (`value_basis` FOB), otherwise the importer's (CIF). In-shell only; kernels are not in the item. Self-trade excluded. |
| `exporter_year` | Exporter × calendar year; key (`year`, `m49`) | `trade_flows`, FAOSTAT prices | Export totals, `unit_value_usd_per_kg`, share of producer exports (producers only, so re-exports are not double counted), `producer_price_usd_per_kg`, `price_gap_usd_per_kg`. |
| `us_shipments_monthly` | Report month × period type × flow × product form; key (`report_month`, `period_type`, `flow`, `product_form`) | ACP | `monthly` and `ytd` rows must never be added together. ACP's `total` form and flow are left out. |
| `us_export_destinations_monthly` | Report month × destination × product form | ACP | Country destinations mapped to M49; regional "Other" rows keep `m49` null. Adds up to monthly export shipments. |
| `us_inventory_monthly` | Report month × inventory item × product form; key (`report_month`, `inventory_item`, `product_form`) | ACP | Carryover + receipts = gross; + adjustments = adjusted; − shipments = estimated marketable inventory. A missing item is zero. |

### Question-level tables

| Table | Grain and key | Built from | Key columns |
| --- | --- | --- | --- |
| `world_supply_year` | Market year; key `market_year` | `supply_balance` | World sums of every PSD measure; `available_supply_mt` = beginning stocks + production (imports left out because at world level they are another geography's exports); `stocks_to_use_pct` = ending stocks / consumption × 100; production by US, Iran, Türkiye, and other; `production_median_mt` and `production_group` (`high` at or above the median of all years in the table, else `low`); year-on-year changes. |
| `importer_year` | Importer × calendar year; key (`year`, `m49`) | `trade_flows` | `import_mt`, `import_kusd`, `unit_value_usd_per_kg` (mixed FOB/CIF), `share_of_world_imports`, `import_rank`, `supplier_count`, tonnes from the US, Iran, Türkiye, and others, the top supplier and its share, `import_mt_yoy_pct`. Imports in a year add up to exports in `exporter_year`. |
| `world_trade_year` | Calendar year; key `year` | `exporter_year`, `importer_year` | World and producer export volume and value, unit values, `reexport_share`, US/Iran/Türkiye shares of producer exports, `producer_hhi` and `importer_hhi` (0-10,000; above 2,500 is highly concentrated), top importer, `weighted_producer_price_usd_per_kg` with `priced_export_share` (the share of producer exports that has a price), year-on-year changes. |
| `price_model_features` | Producer × feature year t; key (`m49`, `feature_year`) | `supply_balance`, `exporter_year`, `world_supply_year`, `world_trade_year`, FAOSTAT prices | Countries with PSD production and an FAOSTAT price: United States, Iran, Türkiye. Features from year t: country production, stocks, stocks-to-use, PSD exports, FAO exports and unit value, world production, stocks-to-use, and producer exports. `producer_price_usd_per_kg` is the price in t (the naive baseline); `target_price_usd_per_kg` is the price in t + 1. `is_training_row` marks rows with a target, a baseline, and every feature (32 rows, feature years 2013-2023). Rows without a target are kept for forecasting. |

**Timing in `price_model_features`.** PSD features come from the market year starting in t
(the harvest of autumn t). Ending stocks close that market year in mid t + 1, so they are only
partly known when the t + 1 price is set; leave them out for a strictly forward-looking model.

## Checks

`sql/serving/checks.sql` is read-only and lists every check with `pass` or `FAIL`, a failure
count, and up to five examples. The pipeline's `checks` stage fails the run on any `FAIL`,
and so does any mismatch in `sql/acp_checks.sql`. The app's Pipeline status page runs the
same file. The checks cover:

- `dim_country`: every code named, every PSD, FAO, and ACP country mapped, 27 EU members.
- `supply_balance`: both balance identities, one row per geography and year, every country row has an M49 code, totals equal the clean table.
- `trade_flows` and `exporter_year`: totals equal the clean exports and imports, source side chosen correctly, producer shares sum to 1, every producer price reaches its exporter-year.
- ACP tables: product forms add up to ACP's total, destinations add up to monthly exports, inventory identities hold, inventory shipments equal the YTD shipment rows.
- `world_supply_year`: totals equal `supply_balance`, every market year present, producer split adds up.
- `importer_year`: imports equal `exporter_year` exports each year, shares sum to 1.
- `world_trade_year`: volumes equal `exporter_year`, HHI and shares in range.
- `price_model_features`: each target equals the next year's baseline price; training rows are complete.

## Adding a gold table

1. Write `sql/serving/<table>.sql`: a header comment with grain, units, and rules, then
   `DROP TABLE IF EXISTS`, `CREATE TABLE ... AS`, and a primary key.
2. Add the name to `TABLES` in `src/serving/build.py` after every table it reads.
3. Add checks to `sql/serving/checks.sql` and a row to the tables above.
4. Run `python -m src.pipeline --stages serving checks` as `postgres`. Until then the app
   builds the table on the fly from the same file.
