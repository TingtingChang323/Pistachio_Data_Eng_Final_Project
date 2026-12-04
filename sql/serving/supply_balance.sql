-- serving.supply_balance: USDA PSD supply and distribution, one row per geography and market year.
--
-- Units and meaning
--   All quantities are metric tons on an in-shell basis (USDA converts kernels to in-shell weight).
--   domestic_consumption_mt is the balance-sheet residual for that geography (food, processing,
--   and loss), not retail or per-capita consumption.
--   total_supply_mt = beginning_stocks_mt + production_mt + imports_mt
--                   = exports_mt + domestic_consumption_mt + ending_stocks_mt
--
-- Time
--   market_year is the PSD split year, e.g. 2015/2016. The US year runs September to August;
--   PSD does not state other countries' start months in this export.
--   aligned_calendar_year = market_year_start + 1, the calendar year holding eight of the twelve
--   months, used to compare with calendar-year FAOSTAT data. It is an approximation.
--
-- Geography
--   European Union (E4) is one region with no M49 code. Its members also appear in PSD
--   (Greece, Italy) with all-zero rows; never add them to the EU row.
--   is_all_zero marks geography-years where PSD reports zero for every measure.
--   There is no World row; a sum across rows covers only the geographies PSD lists.

DROP TABLE IF EXISTS serving.supply_balance;

CREATE TABLE serving.supply_balance AS
WITH latest_snapshot AS (
    SELECT snapshot_id
    FROM raw.usda_psd_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
balance AS (
    SELECT
        psd.snapshot_id,
        psd.geo_code,
        psd.geo_name,
        psd.geo_type,
        psd.market_year,
        psd.market_year_start,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Beginning Stocks')     AS beginning_stocks_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Production')           AS production_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Imports')              AS imports_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Total Supply')         AS total_supply_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Exports')              AS exports_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Domestic Consumption') AS domestic_consumption_mt,
        max(psd.quantity_mt) FILTER (WHERE psd.attribute_name = 'Ending Stocks')        AS ending_stocks_mt
    FROM clean.usda_psd_pistachios AS psd
    JOIN latest_snapshot USING (snapshot_id)
    GROUP BY psd.snapshot_id, psd.geo_code, psd.geo_name, psd.geo_type, psd.market_year, psd.market_year_start
)
SELECT
    b.snapshot_id,
    b.geo_code AS psd_geo_code,
    b.geo_name,
    b.geo_type,
    country.m49,
    COALESCE(country.analysis_group, b.geo_name) AS analysis_group,
    COALESCE(country.role, CASE WHEN b.geo_code = 'E4' THEN 'producer' END) AS role,
    b.market_year,
    b.market_year_start,
    b.market_year_start + 1 AS aligned_calendar_year,
    b.beginning_stocks_mt,
    b.production_mt,
    b.imports_mt,
    b.total_supply_mt,
    b.exports_mt,
    b.domestic_consumption_mt,
    b.ending_stocks_mt,
    -- Quantities are non-negative and supply equals distribution, so zero supply means all zero.
    COALESCE(b.total_supply_mt, 0) = 0 AS is_all_zero
FROM balance AS b
LEFT JOIN serving.dim_country AS country ON country.psd_geo_code = b.geo_code;

ALTER TABLE serving.supply_balance
    ADD PRIMARY KEY (psd_geo_code, market_year);
