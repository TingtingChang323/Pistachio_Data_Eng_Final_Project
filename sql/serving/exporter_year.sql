-- serving.exporter_year: each exporter's in-shell pistachio exports per calendar year,
-- with its share among producers and its farm-gate producer price.
--
-- Built from serving.trade_flows (best_* figures), so totals always match that table.
-- Every exporter-year uses one source_side; see trade_flows.sql for how it is chosen.
--
-- Units
--   export_mt in metric tons, export_kusd in thousand US dollars.
--   unit_value_usd_per_kg = export_kusd / export_mt (thousand USD per tonne equals USD per kg).
--   It is NULL when export_mt is zero. With value_basis = 'cif' it includes freight and insurance.
--   producer_price_usd_per_kg is the FAOSTAT farm-gate price of in-shell pistachios in the same
--   calendar year; NULL where FAOSTAT has no price (e.g. Syria, Afghanistan, Iran after 2023).
--   price_gap_usd_per_kg = unit_value_usd_per_kg - producer_price_usd_per_kg: processing,
--   marketing, transport, and product mix, not profit.
--
-- Shares (producers only; NULL for re-exporters and others)
--   share_of_producer_exports_mt / _value: the exporter's fraction of all producers' exports
--   that year. Re-exporters such as Hong Kong or Germany are left out of the denominator so
--   the same nuts are not counted twice. Producers are listed in serving.dim_country.

DROP TABLE IF EXISTS serving.exporter_year;

CREATE TABLE serving.exporter_year AS
WITH latest_price_snapshot AS (
    SELECT snapshot_id
    FROM raw.fao_prices_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
producer_prices AS (
    SELECT prices.area_m49 AS m49, prices.year, prices.producer_price_usd_per_kg
    FROM clean.fao_pistachio_producer_prices AS prices
    JOIN latest_price_snapshot USING (snapshot_id)
),
exports AS (
    SELECT
        snapshot_id,
        year,
        exporter_m49 AS m49,
        source_side,
        value_basis,
        count(*) FILTER (WHERE best_mt > 0) AS importer_count,
        COALESCE(sum(best_mt), 0)   AS export_mt,
        COALESCE(sum(best_kusd), 0) AS export_kusd
    FROM serving.trade_flows
    GROUP BY snapshot_id, year, exporter_m49, source_side, value_basis
),
producer_totals AS (
    SELECT e.year, sum(e.export_mt) AS producers_mt, sum(e.export_kusd) AS producers_kusd
    FROM exports AS e
    JOIN serving.dim_country AS country USING (m49)
    WHERE country.role = 'producer'
    GROUP BY e.year
)
SELECT
    e.snapshot_id,
    e.year,
    e.m49,
    country.country_name,
    country.analysis_group,
    country.role,
    e.source_side,
    e.value_basis,
    e.importer_count,
    e.export_mt,
    e.export_kusd,
    round(e.export_kusd / NULLIF(e.export_mt, 0), 4) AS unit_value_usd_per_kg,
    CASE WHEN country.role = 'producer'
         THEN e.export_mt / NULLIF(totals.producers_mt, 0) END AS share_of_producer_exports_mt,
    CASE WHEN country.role = 'producer'
         THEN e.export_kusd / NULLIF(totals.producers_kusd, 0) END AS share_of_producer_exports_value,
    price.producer_price_usd_per_kg,
    round(e.export_kusd / NULLIF(e.export_mt, 0) - price.producer_price_usd_per_kg, 4) AS price_gap_usd_per_kg
FROM exports AS e
JOIN serving.dim_country AS country USING (m49)
LEFT JOIN producer_totals AS totals USING (year)
LEFT JOIN producer_prices AS price USING (m49, year);

ALTER TABLE serving.exporter_year
    ADD PRIMARY KEY (year, m49);
