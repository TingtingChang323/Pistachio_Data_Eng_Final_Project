-- serving.world_supply_year: the world pistachio balance, one row per PSD market year.
-- Answers Q1 (did weak harvests tighten supply?) and the consumption half of Q2.
--
-- Built from serving.supply_balance by adding every geography PSD lists. PSD has no World
-- row, so "world" means the sum of those geographies; EU members other than the E4 region
-- report all zeros and add nothing.
--
-- Units: metric tons, in-shell basis. market_year and aligned_calendar_year as in supply_balance.sql.
--
-- Columns
--   available_supply_mt   beginning_stocks_mt + production_mt. Imports are left out: at world
--                         level every imported tonne is another geography's export, so adding
--                         them would count the same nuts twice. (total_supply_mt keeps PSD's
--                         definition, which includes imports, for reference.)
--   stocks_to_use_pct     ending_stocks_mt / domestic_consumption_mt x 100, the usual
--                         tightness measure: lower means tighter.
--   us_/iran_/turkiye_production_mt  the three largest growers; other_production_mt is the rest.
--   production_median_mt  median world production over every market year in the table.
--   production_group      'high' when production_mt >= production_median_mt, else 'low'.
--                         The split moves if the year range changes.
--   *_yoy_pct             change from the previous market year, in percent; NULL for the first.

DROP TABLE IF EXISTS serving.world_supply_year;

CREATE TABLE serving.world_supply_year AS
WITH world AS (
    SELECT
        market_year,
        market_year_start,
        aligned_calendar_year,
        count(*) FILTER (WHERE NOT is_all_zero) AS reporting_geographies,
        sum(beginning_stocks_mt)     AS beginning_stocks_mt,
        sum(production_mt)           AS production_mt,
        sum(imports_mt)              AS imports_mt,
        sum(total_supply_mt)         AS total_supply_mt,
        sum(exports_mt)              AS exports_mt,
        sum(domestic_consumption_mt) AS domestic_consumption_mt,
        sum(ending_stocks_mt)        AS ending_stocks_mt,
        sum(production_mt) FILTER (WHERE psd_geo_code = 'US') AS us_production_mt,
        sum(production_mt) FILTER (WHERE psd_geo_code = 'IR') AS iran_production_mt,
        sum(production_mt) FILTER (WHERE psd_geo_code = 'TU') AS turkiye_production_mt
    FROM serving.supply_balance
    GROUP BY market_year, market_year_start, aligned_calendar_year
),
median AS (
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY production_mt) AS production_median_mt
    FROM world
),
derived AS (
    SELECT
        w.*,
        w.beginning_stocks_mt + w.production_mt AS available_supply_mt,
        w.production_mt - COALESCE(w.us_production_mt, 0) - COALESCE(w.iran_production_mt, 0)
            - COALESCE(w.turkiye_production_mt, 0) AS other_production_mt,
        round(100 * w.ending_stocks_mt / NULLIF(w.domestic_consumption_mt, 0), 2) AS stocks_to_use_pct,
        m.production_median_mt
    FROM world AS w
    CROSS JOIN median AS m
)
SELECT
    market_year,
    market_year_start,
    aligned_calendar_year,
    reporting_geographies,
    beginning_stocks_mt,
    production_mt,
    imports_mt,
    total_supply_mt,
    available_supply_mt,
    exports_mt,
    domestic_consumption_mt,
    ending_stocks_mt,
    stocks_to_use_pct,
    us_production_mt,
    iran_production_mt,
    turkiye_production_mt,
    other_production_mt,
    round(production_median_mt::numeric, 3) AS production_median_mt,
    CASE WHEN production_mt >= production_median_mt THEN 'high' ELSE 'low' END AS production_group,
    round(100 * (production_mt / NULLIF(lag(production_mt) OVER w, 0) - 1), 2) AS production_yoy_pct,
    round(100 * (available_supply_mt / NULLIF(lag(available_supply_mt) OVER w, 0) - 1), 2) AS available_supply_yoy_pct,
    round(100 * (ending_stocks_mt / NULLIF(lag(ending_stocks_mt) OVER w, 0) - 1), 2) AS ending_stocks_yoy_pct,
    round(100 * (domestic_consumption_mt / NULLIF(lag(domestic_consumption_mt) OVER w, 0) - 1), 2) AS consumption_yoy_pct,
    round(100 * (exports_mt / NULLIF(lag(exports_mt) OVER w, 0) - 1), 2) AS exports_yoy_pct
FROM derived
WINDOW w AS (ORDER BY market_year_start);

ALTER TABLE serving.world_supply_year
    ADD PRIMARY KEY (market_year),
    ADD CHECK (production_group IN ('high', 'low'));
