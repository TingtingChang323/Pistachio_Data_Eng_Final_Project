-- serving.importer_year: each importer's in-shell pistachio imports per calendar year,
-- with its share of world imports and where the nuts came from. Answers the trade half of Q2.
--
-- Built from serving.trade_flows (best_* figures), so totals match that table and
-- serving.exporter_year: the sum of import_mt over importers in a year equals the sum of
-- export_mt over exporters.
--
-- Units: metric tons and thousand US dollars. unit_value_usd_per_kg = import_kusd / import_mt;
-- the value basis is mixed (FOB or CIF per supplier, see trade_flows.sql).
--
-- Columns
--   share_of_world_imports  fraction of all importers' import_mt that year.
--   import_rank             1 = largest importer by import_mt that year.
--   supplier_count          suppliers with best_mt > 0.
--   from_us_mt, from_iran_mt, from_turkiye_mt  imports from the three largest growers;
--                           from_other_mt is the rest (other growers and re-exporters).
--   top_supplier_*          the supplier with the largest best_mt (ties broken by M49 code).
--   import_mt_yoy_pct       change from the importer's previous year, NULL when that year is
--                           missing or zero.

DROP TABLE IF EXISTS serving.importer_year;

CREATE TABLE serving.importer_year AS
WITH flows AS (
    SELECT snapshot_id, year, importer_m49, exporter_m49, exporter_name,
           COALESCE(best_mt, 0) AS mt, COALESCE(best_kusd, 0) AS kusd
    FROM serving.trade_flows
),
imports AS (
    SELECT
        snapshot_id,
        year,
        importer_m49 AS m49,
        count(*) FILTER (WHERE mt > 0) AS supplier_count,
        sum(mt)   AS import_mt,
        sum(kusd) AS import_kusd,
        sum(mt) FILTER (WHERE exporter_m49 = '840') AS from_us_mt,
        sum(mt) FILTER (WHERE exporter_m49 = '364') AS from_iran_mt,
        sum(mt) FILTER (WHERE exporter_m49 = '792') AS from_turkiye_mt
    FROM flows
    GROUP BY snapshot_id, year, importer_m49
),
top_supplier AS (
    SELECT DISTINCT ON (year, importer_m49)
        year, importer_m49 AS m49, exporter_m49 AS top_supplier_m49,
        exporter_name AS top_supplier_name, mt AS top_supplier_mt
    FROM flows
    WHERE mt > 0
    ORDER BY year, importer_m49, mt DESC, exporter_m49
),
world AS (
    SELECT year, sum(import_mt) AS world_import_mt
    FROM imports
    GROUP BY year
)
SELECT
    i.snapshot_id,
    i.year,
    i.m49,
    country.country_name,
    country.analysis_group,
    country.role,
    country.is_eu27,
    i.import_mt,
    i.import_kusd,
    round(i.import_kusd / NULLIF(i.import_mt, 0), 4) AS unit_value_usd_per_kg,
    i.import_mt / NULLIF(w.world_import_mt, 0) AS share_of_world_imports,
    rank() OVER (PARTITION BY i.year ORDER BY i.import_mt DESC) AS import_rank,
    i.supplier_count,
    COALESCE(i.from_us_mt, 0)      AS from_us_mt,
    COALESCE(i.from_iran_mt, 0)    AS from_iran_mt,
    COALESCE(i.from_turkiye_mt, 0) AS from_turkiye_mt,
    i.import_mt - COALESCE(i.from_us_mt, 0) - COALESCE(i.from_iran_mt, 0)
        - COALESCE(i.from_turkiye_mt, 0) AS from_other_mt,
    t.top_supplier_m49,
    t.top_supplier_name,
    t.top_supplier_mt / NULLIF(i.import_mt, 0) AS top_supplier_share,
    round(100 * (i.import_mt / NULLIF(prev.import_mt, 0) - 1), 2) AS import_mt_yoy_pct
FROM imports AS i
JOIN serving.dim_country AS country USING (m49)
JOIN world AS w USING (year)
LEFT JOIN top_supplier AS t USING (year, m49)
LEFT JOIN imports AS prev ON prev.m49 = i.m49 AND prev.year = i.year - 1;

ALTER TABLE serving.importer_year
    ADD PRIMARY KEY (year, m49);
