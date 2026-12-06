-- serving.world_trade_year: world in-shell pistachio trade per calendar year: volume, unit
-- values, concentration, and producer prices. Answers Q2 (how trade changed) and gives the
-- yearly series for Q3 (volumes vs unit values and producer prices).
--
-- Built from serving.exporter_year and serving.importer_year, so totals match both.
-- Source: FAOSTAT, item 223 "Pistachios, in shell", 2000-2024; shelled kernels are not included.
--
-- Units: metric tons, thousand US dollars, US dollars per kg.
--
-- Columns
--   world_export_mt        all exporters, re-exporters included. Nuts that pass through a
--                          re-exporter (Hong Kong, UAE, Germany...) are counted at each border.
--   producer_export_mt     exporters with role = 'producer' only: closer to the first sale.
--   reexport_share         re-exporters' share of world_export_mt.
--   *_unit_value_usd_per_kg  value / quantity. Mixed FOB and CIF basis; see trade_flows.sql.
--   us_/iran_/turkiye_share  share of producer_export_mt.
--   producer_hhi           Herfindahl-Hirschman index of producer export shares, 0-10000:
--                          above 2500 counts as highly concentrated.
--   importer_hhi           the same over importers' share of world imports.
--   top_importer_*         the largest importer that year.
--   weighted_producer_price_usd_per_kg  FAOSTAT farm-gate prices averaged over producers,
--                          weighted by their export_mt. Only producers with a price count;
--                          priced_export_share says what fraction of producer_export_mt they
--                          cover (Iran has no price after 2023, Syria and Afghanistan never).
--   *_yoy_pct              change from the previous year, in percent.

DROP TABLE IF EXISTS serving.world_trade_year;

CREATE TABLE serving.world_trade_year AS
WITH exporters AS (
    SELECT
        year,
        count(*) FILTER (WHERE export_mt > 0) AS exporter_count,
        sum(export_mt)   AS world_export_mt,
        sum(export_kusd) AS world_export_kusd,
        sum(export_mt)   FILTER (WHERE role = 'producer')   AS producer_export_mt,
        sum(export_kusd) FILTER (WHERE role = 'producer')   AS producer_export_kusd,
        sum(export_mt)   FILTER (WHERE role = 'reexporter') AS reexporter_export_mt,
        sum(share_of_producer_exports_mt) FILTER (WHERE m49 = '840') AS us_share,
        sum(share_of_producer_exports_mt) FILTER (WHERE m49 = '364') AS iran_share,
        sum(share_of_producer_exports_mt) FILTER (WHERE m49 = '792') AS turkiye_share,
        round(10000 * sum(share_of_producer_exports_mt ^ 2), 1) AS producer_hhi,
        sum(export_mt * producer_price_usd_per_kg) FILTER (WHERE role = 'producer')
            / NULLIF(sum(export_mt) FILTER (WHERE role = 'producer'
                                            AND producer_price_usd_per_kg IS NOT NULL), 0)
            AS weighted_producer_price_usd_per_kg,
        sum(export_mt) FILTER (WHERE role = 'producer' AND producer_price_usd_per_kg IS NOT NULL)
            AS priced_export_mt
    FROM serving.exporter_year
    GROUP BY year
),
importers AS (
    SELECT
        year,
        count(*) FILTER (WHERE import_mt > 0) AS importer_count,
        round(10000 * sum(share_of_world_imports ^ 2), 1) AS importer_hhi
    FROM serving.importer_year
    GROUP BY year
),
top_importer AS (
    SELECT DISTINCT ON (year)
        year, m49 AS top_importer_m49, country_name AS top_importer_name,
        share_of_world_imports AS top_importer_share
    FROM serving.importer_year
    ORDER BY year, import_mt DESC, m49
),
yearly AS (
    SELECT
        e.year,
        e.exporter_count,
        i.importer_count,
        e.world_export_mt,
        e.world_export_kusd,
        round(e.world_export_kusd / NULLIF(e.world_export_mt, 0), 4) AS world_unit_value_usd_per_kg,
        e.producer_export_mt,
        e.producer_export_kusd,
        round(e.producer_export_kusd / NULLIF(e.producer_export_mt, 0), 4) AS producer_unit_value_usd_per_kg,
        COALESCE(e.reexporter_export_mt, 0) AS reexporter_export_mt,
        COALESCE(e.reexporter_export_mt, 0) / NULLIF(e.world_export_mt, 0) AS reexport_share,
        e.us_share,
        e.iran_share,
        e.turkiye_share,
        e.producer_hhi,
        i.importer_hhi,
        t.top_importer_m49,
        t.top_importer_name,
        t.top_importer_share,
        round(e.weighted_producer_price_usd_per_kg, 4) AS weighted_producer_price_usd_per_kg,
        e.priced_export_mt / NULLIF(e.producer_export_mt, 0) AS priced_export_share
    FROM exporters AS e
    JOIN importers AS i USING (year)
    LEFT JOIN top_importer AS t USING (year)
)
SELECT
    y.*,
    round(100 * (producer_export_mt / NULLIF(lag(producer_export_mt) OVER w, 0) - 1), 2)
        AS producer_export_mt_yoy_pct,
    round(100 * (producer_unit_value_usd_per_kg / NULLIF(lag(producer_unit_value_usd_per_kg) OVER w, 0) - 1), 2)
        AS producer_unit_value_yoy_pct
FROM yearly AS y
WINDOW w AS (ORDER BY year);

ALTER TABLE serving.world_trade_year
    ADD PRIMARY KEY (year);
