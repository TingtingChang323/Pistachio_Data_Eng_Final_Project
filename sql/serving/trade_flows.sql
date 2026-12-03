-- serving.trade_flows: bilateral pistachio trade, one row per exporter, importer, and calendar year.
--
-- Source: FAOSTAT Detailed Trade Matrix, item 223 "Pistachios, in shell", 2000-2024.
-- Shelled kernels are not in this item, so these flows cover in-shell trade only.
--
-- Each flow can be reported twice: by the exporter (its exports to the importer) and by the
-- importer (its imports from the exporter). Both are kept, and best_* picks one side:
--   source_side = 'exporter'  the exporter reported any exports that year, so its own figures
--                             are used for all its partners
--   source_side = 'importer'  the exporter reported no exports that year (Iran in several years,
--                             Syria and Afghanistan in most), so partners' import figures are used
-- The choice is made per exporter and year, so an exporter's yearly total never mixes sides.
-- When the exporter reported but did not list a partner, best_* is NULL for that flow.
--
-- Units: quantities in metric tons, values in thousand US dollars.
-- value_basis: exporter-reported values are FOB; importer-reported values are CIF, which
-- includes freight and insurance and so runs higher for the same shipment.
-- Self-trade rows (reporter = partner) are excluded.

DROP TABLE IF EXISTS serving.trade_flows;

CREATE TABLE serving.trade_flows AS
WITH latest_snapshot AS (
    SELECT snapshot_id
    FROM raw.fao_trade_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
fao AS (
    SELECT trade.*
    FROM clean.fao_pistachio_trade AS trade
    JOIN latest_snapshot USING (snapshot_id)
    WHERE NOT trade.is_self_trade
),
exporter_reported AS (
    SELECT snapshot_id, year,
           reporter_m49 AS exporter_m49, partner_m49 AS importer_m49,
           quantity_mt, value_kusd, value_flag
    FROM fao
    WHERE flow = 'export'
),
importer_reported AS (
    SELECT snapshot_id, year,
           partner_m49 AS exporter_m49, reporter_m49 AS importer_m49,
           quantity_mt, value_kusd, value_flag
    FROM fao
    WHERE flow = 'import'
),
exporters_reporting AS (
    -- Exporter-years with at least one exporter-reported flow.
    SELECT DISTINCT year, exporter_m49
    FROM exporter_reported
),
flows AS (
    SELECT
        COALESCE(e.snapshot_id, i.snapshot_id) AS snapshot_id,
        COALESCE(e.year, i.year) AS year,
        COALESCE(e.exporter_m49, i.exporter_m49) AS exporter_m49,
        COALESCE(e.importer_m49, i.importer_m49) AS importer_m49,
        e.quantity_mt AS exporter_reported_mt,
        e.value_kusd  AS exporter_reported_kusd,
        e.value_flag  AS exporter_value_flag,
        i.quantity_mt AS importer_reported_mt,
        i.value_kusd  AS importer_reported_kusd,
        i.value_flag  AS importer_value_flag
    FROM exporter_reported AS e
    FULL JOIN importer_reported AS i
      ON i.year = e.year AND i.exporter_m49 = e.exporter_m49 AND i.importer_m49 = e.importer_m49
),
sided AS (
    SELECT
        f.*,
        CASE WHEN r.exporter_m49 IS NOT NULL THEN 'exporter' ELSE 'importer' END AS source_side
    FROM flows AS f
    LEFT JOIN exporters_reporting AS r
      ON r.year = f.year AND r.exporter_m49 = f.exporter_m49
)
SELECT
    f.snapshot_id,
    f.year,
    f.exporter_m49,
    exporter.country_name AS exporter_name,
    f.importer_m49,
    importer.country_name AS importer_name,
    f.exporter_reported_mt,
    f.exporter_reported_kusd,
    f.importer_reported_mt,
    f.importer_reported_kusd,
    f.source_side,
    CASE f.source_side WHEN 'exporter' THEN f.exporter_reported_mt   ELSE f.importer_reported_mt   END AS best_mt,
    CASE f.source_side WHEN 'exporter' THEN f.exporter_reported_kusd ELSE f.importer_reported_kusd END AS best_kusd,
    CASE f.source_side WHEN 'exporter' THEN 'fob' ELSE 'cif' END AS value_basis,
    CASE f.source_side WHEN 'exporter' THEN f.exporter_value_flag ELSE f.importer_value_flag END AS best_value_flag
FROM sided AS f
JOIN serving.dim_country AS exporter ON exporter.m49 = f.exporter_m49
JOIN serving.dim_country AS importer ON importer.m49 = f.importer_m49;

ALTER TABLE serving.trade_flows
    ADD PRIMARY KEY (year, exporter_m49, importer_m49),
    ADD CHECK (source_side IN ('exporter', 'importer')),
    ADD CHECK (value_basis IN ('fob', 'cif'));
