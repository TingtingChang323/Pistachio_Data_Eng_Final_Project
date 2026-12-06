-- serving.price_model_features: a modelling table for Q4: can harvest volumes, ending stocks,
-- and export demand in year t predict a grower's producer price in year t + 1?
-- One row per producing country and feature year.
--
-- Countries: those with PSD production and at least one FAOSTAT producer price
-- (United States, Iran, Türkiye). The EU is one PSD region with no single price, so it is out.
--
-- Timing (feature_year = t, target_year = t + 1)
--   PSD features come from the market year starting in t (the harvest picked in autumn t).
--     ending_stocks_mt closes that market year, in mid t + 1 (August for the US), so it is
--     known only partway into the target year. Drop it for a strict ex-ante model.
--   FAO trade features come from calendar year t.
--   producer_price_usd_per_kg is the FAOSTAT price in calendar year t: the historical-price
--     (naive) baseline predicts target_price_usd_per_kg = producer_price_usd_per_kg.
--   target_price_usd_per_kg is the price in calendar year t + 1.
--
-- Rows without a target (the latest feature year, or a country missing a price) are kept so the
-- table can also score a forecast; is_training_row marks rows with a target, a baseline price,
-- and every feature. Overlap of PSD (2013/14 onward) and prices (to 2024) gives at most
-- feature years 2013-2023, so at most 11 rows per country: keep models simple.
--
-- Units: metric tons in-shell; prices and unit values in US dollars per kg.
-- world_* columns repeat serving.world_supply_year and serving.world_trade_year for year t.

DROP TABLE IF EXISTS serving.price_model_features;

CREATE TABLE serving.price_model_features AS
WITH latest_price_snapshot AS (
    SELECT snapshot_id
    FROM raw.fao_prices_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
prices AS (
    SELECT p.area_m49 AS m49, p.year, p.producer_price_usd_per_kg
    FROM clean.fao_pistachio_producer_prices AS p
    JOIN latest_price_snapshot USING (snapshot_id)
),
countries AS (
    SELECT s.m49, s.psd_geo_code
    FROM serving.supply_balance AS s
    WHERE s.m49 IN (SELECT m49 FROM prices)
    GROUP BY s.m49, s.psd_geo_code
    HAVING sum(s.production_mt) > 0
),
features AS (
    SELECT
        s.m49,
        s.psd_geo_code,
        s.market_year,
        s.market_year_start AS feature_year,
        s.production_mt,
        s.beginning_stocks_mt,
        s.ending_stocks_mt,
        s.exports_mt AS psd_exports_mt,
        s.domestic_consumption_mt,
        -- Use = domestic consumption + exports (USDA's definition): exporters such as Iran sell most
        -- of the crop abroad, so consumption alone would put their stocks-to-use far above 100%.
        round(100 * s.ending_stocks_mt
              / NULLIF(s.domestic_consumption_mt + s.exports_mt, 0), 2) AS stocks_to_use_pct,
        round(100 * (s.production_mt / NULLIF(lag(s.production_mt) OVER (PARTITION BY s.m49
                                                ORDER BY s.market_year_start), 0) - 1), 2)
            AS production_yoy_pct
    FROM serving.supply_balance AS s
    JOIN countries USING (m49, psd_geo_code)
)
SELECT
    f.m49,
    country.country_name,
    f.psd_geo_code,
    f.feature_year,
    f.feature_year + 1 AS target_year,
    f.market_year,
    -- Country supply (PSD, market year starting in t)
    f.production_mt,
    f.production_yoy_pct,
    f.beginning_stocks_mt,
    f.ending_stocks_mt,
    f.stocks_to_use_pct,
    f.psd_exports_mt,
    f.domestic_consumption_mt,
    -- Country export demand (FAO, calendar year t)
    e.export_mt,
    e.unit_value_usd_per_kg AS export_unit_value_usd_per_kg,
    e.share_of_producer_exports_mt,
    -- World context, year t
    ws.production_mt       AS world_production_mt,
    ws.ending_stocks_mt    AS world_ending_stocks_mt,
    ws.stocks_to_use_pct   AS world_stocks_to_use_pct,
    wt.producer_export_mt  AS world_producer_export_mt,
    wt.producer_unit_value_usd_per_kg AS world_producer_unit_value_usd_per_kg,
    -- Baseline and target
    p0.producer_price_usd_per_kg AS producer_price_usd_per_kg,
    p1.producer_price_usd_per_kg AS target_price_usd_per_kg,
    round(100 * (p1.producer_price_usd_per_kg / p0.producer_price_usd_per_kg - 1), 2) AS target_change_pct,
    (p0.producer_price_usd_per_kg IS NOT NULL AND p1.producer_price_usd_per_kg IS NOT NULL
     AND f.production_mt IS NOT NULL AND f.ending_stocks_mt IS NOT NULL
     AND e.export_mt IS NOT NULL AND ws.production_mt IS NOT NULL
     AND wt.producer_export_mt IS NOT NULL) AS is_training_row
FROM features AS f
JOIN serving.dim_country AS country USING (m49)
LEFT JOIN serving.exporter_year AS e ON e.m49 = f.m49 AND e.year = f.feature_year
LEFT JOIN serving.world_supply_year AS ws ON ws.market_year_start = f.feature_year
LEFT JOIN serving.world_trade_year AS wt ON wt.year = f.feature_year
LEFT JOIN prices AS p0 ON p0.m49 = f.m49 AND p0.year = f.feature_year
LEFT JOIN prices AS p1 ON p1.m49 = f.m49 AND p1.year = f.feature_year + 1;

ALTER TABLE serving.price_model_features
    ADD PRIMARY KEY (m49, feature_year);
