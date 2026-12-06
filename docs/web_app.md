# Pistachio Market Explorer (web app)

A Streamlit app that reads the gold (`serving`) tables live and answers research questions
Q1-Q4, produces downloadable reports, and shows the pipeline's state. It writes nothing
to the database.

## Running

```bash
python -m pip install -r requirements.txt   # streamlit, which brings pandas, numpy, altair
# Set the PG* variables for the shared database (README, "Shared Database"); `team` is enough.
streamlit run app/streamlit_app.py          # http://localhost:8501
```

`psql` must be on the `PATH`: the app queries the database through it, like the pipeline,
so it needs no database driver and uses the same `~/.pgpass` and SSL settings.

## Pages

| Page | Shows | Controls |
| --- | --- | --- |
| Overview | Headline metrics, a one-line answer for each question, data coverage per source | |
| Q1 · Supply | World production split into high and low years at the median, available supply and stocks, stocks-to-use, production vs ending stocks, production by producer, averages for high vs low years, ACP marketable inventory and crop receipts | Market-year range |
| Q2 · Demand & trade | World consumption and exports, consumption by largest consumers, producer vs re-exporter exports, importer shares over time, top 20 importers, market concentration, US shipments by product form and destination | Importers, year, flow, crop year |
| Q3 · Markets & prices | Producer export volume, export unit value vs producer price (separate panels, no second y-axis), yearly change in volume vs unit value, unit value and producer price per exporter, correlations | Exporters |
| Q4 · Price prediction | Backtest scores, actual vs predicted prices per country, coefficients, forecasts for the next year without a price, feature table | Features, ridge penalty, minimum training rows |
| Live reports | A report recomputed from the current data, by section, downloadable as Markdown or standalone HTML | Sections, Q4 features |
| Pipeline status | Source snapshots, row counts for bronze, silver, and gold, which gold tables are published, the serving checks on demand | Run checks now |

Every chart has a hover tooltip and a **Table view** with the plotted rows. Colors follow
the entity: United States blue, Iran orange, Türkiye aqua, everything else gray.

## How it works

| File | Role |
| --- | --- |
| `app/streamlit_app.py` | Entry point: page navigation and the sidebar (connection, refresh, unpublished-table notice) |
| `app/db.py` | Every database read. Runs `COPY (...) TO STDOUT` through `psql` and parses the CSV. Results are cached for five minutes (`CACHE_SECONDS`); **Refresh data** clears the cache. |
| `app/analysis.py` | Findings for Q1-Q3, computed from the gold tables: the sentences the pages and reports show |
| `app/model.py` | Q4 models and backtest |
| `app/report.py` | Builds the report as blocks and renders them to Markdown and HTML |
| `app/charts.py` | Altair chart helpers, palette, and display names |
| `app/views/*.py` | One file per page |

**Unpublished gold tables.** If a table listed in `src/serving/build.py` does not exist on
the server yet, `db.py` builds it from its `sql/serving/<table>.sql` file in the session's
temporary schema before each read, and points the query at it. The sidebar and the Pipeline
status page say which tables are built this way. Publishing them
(`python -m src.pipeline --stages serving checks` as `postgres`) removes the notice and
makes the pages faster.

**Findings are computed, not written.** Headlines and bullet points are generated from the
current data, and their wording follows the numbers. For example, Q3 calls a correlation
weak when |r| < 0.3. After a reload the text matches the new data.

## Q4 method

- Target: log change in producer price, log(price in t + 1 / price in t), so the three
  countries share one model despite different price levels.
- Baseline: no change (price in t + 1 = price in t). "Drift only" adds the average
  historical log change.
- Model: least squares on standardized features with a ridge penalty (default 1.0), and an
  unpenalized intercept.
- Features: year-on-year log change in country production, country exports, world
  production, and world producer exports; country and world stocks-to-use. The default set
  is country harvest change, stocks-to-use, and export demand change.
- Backtest: expanding window. To predict feature year T, a model is fit only on rows whose
  target year is T or earlier, then scored on year T. Scores are MAE, RMSE, and MAPE in
  US$/kg, and skill = 1 - MAE / baseline MAE.
- With the default settings: 17 out-of-sample predictions for 2019-2024; baseline MAE
  $0.81/kg, drift only $0.71, model $0.72. With this few rows, treat the comparison as
  indicative. Stocks-to-use features are partly known only after the price is set (see the
  [serving dictionary](serving_data_dictionary.md)).

## Extending

- **New page:** add `app/views/<page>.py` and register it with `st.Page` in
  `app/streamlit_app.py`.
- **New gold table:** follow "Adding a gold table" in the
  [serving dictionary](serving_data_dictionary.md); read it with `db.table("<name>")`.
- **New report section:** add it to `SECTIONS` and `build()` in `app/report.py`.

## Limits

- The app runs locally. Hosting it for the team would put database credentials on a
  server; the RDS instance accepts connections from any IP, so restrict access first.
- The first load of a page that uses unpublished tables takes a few seconds while they are
  built; later loads come from the cache.
