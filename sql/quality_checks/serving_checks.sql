-- Checks for the serving tables. Read-only.
-- Run after python -m src.serving.build:
--     psql -X -v ON_ERROR_STOP=1 -f sql/quality_checks/serving_checks.sql
-- Each check collects its failing rows; it passes when there are none.
-- The output shows the failure count and up to five examples per check.

WITH latest_psd AS (
    SELECT snapshot_id
    FROM raw.usda_psd_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
psd AS (
    SELECT clean.*
    FROM clean.usda_psd_pistachios AS clean
    JOIN latest_psd USING (snapshot_id)
),
psd_totals AS (
    SELECT attribute_name, sum(quantity_mt) AS clean_total
    FROM psd
    GROUP BY attribute_name
),
latest_fao AS (
    SELECT snapshot_id
    FROM raw.fao_trade_snapshots
    ORDER BY manifest ->> 'retrieved_on' DESC
    LIMIT 1
),
fao_totals AS (
    -- Clean FAO totals per year and flow, without self-trade, which serving excludes.
    SELECT year, flow, sum(quantity_mt) AS clean_mt, sum(value_kusd) AS clean_kusd
    FROM clean.fao_pistachio_trade
    JOIN latest_fao USING (snapshot_id)
    WHERE NOT is_self_trade
    GROUP BY year, flow
),
flow_totals AS (
    SELECT year,
           sum(exporter_reported_mt) AS exporter_mt, sum(exporter_reported_kusd) AS exporter_kusd,
           sum(importer_reported_mt) AS importer_mt, sum(importer_reported_kusd) AS importer_kusd,
           COALESCE(sum(best_mt), 0) AS best_mt, COALESCE(sum(best_kusd), 0) AS best_kusd
    FROM serving.trade_flows
    GROUP BY year
),
inventory AS (
    -- One row per month and product form; missing items (blank PDF cells) count as zero.
    SELECT report_month, product_form,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'carryover')                      AS carryover,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'crop_receipts')                  AS crop_receipts,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'gross_inventory')                AS gross,
           sum(quantity_lb) FILTER (WHERE inventory_item IN ('inshell_shrinkage', 'shelling_adjustments',
                                                             'other_adjustments'))           AS adjustments,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'adjusted_inventory')             AS adjusted,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'domestic_shipments')             AS domestic,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'export_shipments')               AS export,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'total_shipments')                AS shipped,
           sum(quantity_lb) FILTER (WHERE inventory_item = 'estimated_marketable_inventory') AS marketable
    FROM serving.us_inventory_monthly
    GROUP BY report_month, product_form
),
serving_totals (attribute_name, serving_total) AS (
    SELECT 'Beginning Stocks', sum(beginning_stocks_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Production', sum(production_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Imports', sum(imports_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Total Supply', sum(total_supply_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Exports', sum(exports_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Domestic Consumption', sum(domestic_consumption_mt) FROM serving.supply_balance
    UNION ALL SELECT 'Ending Stocks', sum(ending_stocks_mt) FROM serving.supply_balance
),
checks (check_name, failures) AS (

    -- dim_country ---------------------------------------------------------------

    -- A mapped code with no FAO name is a typo or a code FAOSTAT does not use.
    SELECT 'dim_country: every code has a country name', ARRAY(
        SELECT m49 FROM serving.dim_country WHERE country_name IS NULL ORDER BY 1)

    UNION ALL SELECT 'dim_country: every PSD country code is mapped', ARRAY(
        SELECT DISTINCT geo_code FROM psd
        WHERE geo_type = 'individual'
          AND geo_code NOT IN (SELECT psd_geo_code FROM serving.dim_country WHERE psd_geo_code IS NOT NULL)
        ORDER BY 1)

    UNION ALL SELECT 'dim_country: every ACP destination country is mapped', ARRAY(
        SELECT DISTINCT destination_raw FROM clean.acp_export_destinations
        WHERE destination_type = 'country'
          AND destination_raw NOT IN (SELECT acp_name FROM serving.dim_country WHERE acp_name IS NOT NULL)
        ORDER BY 1)

    UNION ALL SELECT 'dim_country: every FAO country is present', ARRAY(
        SELECT m49 FROM (SELECT reporter_m49 AS m49 FROM clean.fao_pistachio_trade
                         UNION SELECT partner_m49 FROM clean.fao_pistachio_trade
                         UNION SELECT area_m49 FROM clean.fao_pistachio_producer_prices) AS codes
        WHERE m49 NOT IN (SELECT m49 FROM serving.dim_country)
        ORDER BY 1)

    UNION ALL SELECT 'dim_country: the EU has 27 members', ARRAY(
        SELECT count(*) || ' members' FROM serving.dim_country WHERE is_eu27
        HAVING count(*) <> 27)

    -- supply_balance ------------------------------------------------------------

    UNION ALL SELECT 'supply_balance: one row per PSD geography and market year', ARRAY(
        SELECT DISTINCT geo_code || ' ' || market_year FROM psd
        WHERE (geo_code, market_year) NOT IN (SELECT psd_geo_code, market_year FROM serving.supply_balance)
        ORDER BY 1)

    UNION ALL SELECT 'supply_balance: beginning stocks + production + imports = total supply', ARRAY(
        SELECT psd_geo_code || ' ' || market_year FROM serving.supply_balance
        WHERE beginning_stocks_mt + production_mt + imports_mt <> total_supply_mt
        ORDER BY 1)

    UNION ALL SELECT 'supply_balance: exports + consumption + ending stocks = total supply', ARRAY(
        SELECT psd_geo_code || ' ' || market_year FROM serving.supply_balance
        WHERE exports_mt + domestic_consumption_mt + ending_stocks_mt <> total_supply_mt
        ORDER BY 1)

    UNION ALL SELECT 'supply_balance: every country row has an M49 code', ARRAY(
        SELECT psd_geo_code FROM serving.supply_balance
        WHERE geo_type = 'individual' AND m49 IS NULL
        ORDER BY 1)

    UNION ALL SELECT 'supply_balance: totals equal clean.usda_psd_pistachios', ARRAY(
        SELECT attribute_name || ': clean ' || clean_total || ', serving ' || serving_total
        FROM psd_totals JOIN serving_totals USING (attribute_name)
        WHERE clean_total IS DISTINCT FROM serving_total
        ORDER BY 1)

    -- trade_flows ---------------------------------------------------------------

    UNION ALL SELECT 'trade_flows: exporter-reported totals equal clean exports', ARRAY(
        SELECT year::text FROM fao_totals JOIN flow_totals USING (year)
        WHERE flow = 'export' AND (clean_mt, clean_kusd) IS DISTINCT FROM (exporter_mt, exporter_kusd)
        ORDER BY 1)

    UNION ALL SELECT 'trade_flows: importer-reported totals equal clean imports', ARRAY(
        SELECT year::text FROM fao_totals JOIN flow_totals USING (year)
        WHERE flow = 'import' AND (clean_mt, clean_kusd) IS DISTINCT FROM (importer_mt, importer_kusd)
        ORDER BY 1)

    -- Any exporter-reported flow means the exporter reported that year, so the whole
    -- exporter-year must use the exporter side; otherwise it must use the importer side.
    UNION ALL SELECT 'trade_flows: source side follows whether the exporter reported', ARRAY(
        SELECT year || ' ' || exporter_name FROM serving.trade_flows
        GROUP BY year, exporter_name
        HAVING count(DISTINCT source_side) > 1
            OR (bool_or(exporter_reported_mt IS NOT NULL)) <> bool_and(source_side = 'exporter')
        ORDER BY 1)

    -- exporter_year -------------------------------------------------------------

    UNION ALL SELECT 'exporter_year: totals equal trade_flows best figures', ARRAY(
        SELECT year::text FROM flow_totals
        JOIN (SELECT year, sum(export_mt) AS export_mt, sum(export_kusd) AS export_kusd
              FROM serving.exporter_year GROUP BY year) AS yearly USING (year)
        WHERE (best_mt, best_kusd) IS DISTINCT FROM (export_mt, export_kusd)
        ORDER BY 1)

    UNION ALL SELECT 'exporter_year: producer shares sum to 1 each year', ARRAY(
        SELECT year::text FROM serving.exporter_year
        WHERE role = 'producer'
        GROUP BY year
        HAVING abs(sum(share_of_producer_exports_mt) - 1) > 1e-9
            OR abs(sum(share_of_producer_exports_value) - 1) > 1e-9
        ORDER BY 1)

    UNION ALL SELECT 'exporter_year: every FAO producer price reaches its exporter-year', ARRAY(
        SELECT p.area_name || ' ' || p.year FROM clean.fao_pistachio_producer_prices AS p
        JOIN serving.exporter_year AS e ON e.m49 = p.area_m49 AND e.year = p.year
        WHERE p.snapshot_id = (SELECT snapshot_id FROM raw.fao_prices_snapshots
                               ORDER BY manifest ->> 'retrieved_on' DESC LIMIT 1)
          AND e.producer_price_usd_per_kg IS DISTINCT FROM p.producer_price_usd_per_kg
        ORDER BY 1)

    -- us_shipments_monthly ------------------------------------------------------

    -- ACP prints a total across product forms; the four forms kept in serving must add up to it.
    UNION ALL SELECT 'us_shipments_monthly: product forms add up to the ACP total', ARRAY(
        SELECT acp.report_month || ' ' || acp.period_type || ' ' || acp.flow
        FROM clean.acp_shipments AS acp
        LEFT JOIN (SELECT report_month, period_type, flow, sum(quantity_lb) AS forms_lb
                   FROM serving.us_shipments_monthly
                   GROUP BY report_month, period_type, flow) AS s USING (report_month, period_type, flow)
        WHERE acp.product_form = 'total' AND acp.flow <> 'total'
          AND acp.quantity_lb IS DISTINCT FROM s.forms_lb
        ORDER BY 1)

    -- us_export_destinations_monthly --------------------------------------------

    UNION ALL SELECT 'us_export_destinations_monthly: destinations add up to monthly exports', ARRAY(
        SELECT s.report_month || ' ' || s.product_form
        FROM serving.us_shipments_monthly AS s
        LEFT JOIN (SELECT report_month, product_form, sum(quantity_lb) AS destinations_lb
                   FROM serving.us_export_destinations_monthly
                   GROUP BY report_month, product_form) AS d USING (report_month, product_form)
        WHERE s.flow = 'export' AND s.period_type = 'monthly'
          AND s.quantity_lb IS DISTINCT FROM d.destinations_lb
        ORDER BY 1)

    UNION ALL SELECT 'us_export_destinations_monthly: every country has an M49 code', ARRAY(
        SELECT DISTINCT acp_destination FROM serving.us_export_destinations_monthly
        WHERE destination_type = 'country' AND m49 IS NULL
        ORDER BY 1)

    -- us_inventory_monthly ------------------------------------------------------

    UNION ALL SELECT 'us_inventory_monthly: inventory account identities hold', ARRAY(
        SELECT report_month || ' ' || product_form FROM inventory
        WHERE gross <> COALESCE(carryover, 0) + COALESCE(crop_receipts, 0)
           OR adjusted <> gross + COALESCE(adjustments, 0)
           OR shipped <> domestic + export
           OR marketable <> adjusted - shipped
        ORDER BY 1)

    UNION ALL SELECT 'us_inventory_monthly: shipments equal ytd rows in us_shipments_monthly', ARRAY(
        SELECT i.report_month || ' ' || i.product_form || ' ' || s.flow
        FROM inventory AS i
        JOIN serving.us_shipments_monthly AS s USING (report_month, product_form)
        WHERE s.period_type = 'ytd'
          AND s.quantity_lb IS DISTINCT FROM CASE s.flow WHEN 'export' THEN i.export ELSE i.domestic END
        ORDER BY 1)

    -- world_supply_year ---------------------------------------------------------

    UNION ALL SELECT 'world_supply_year: totals equal the sum of supply_balance', ARRAY(
        SELECT w.market_year FROM serving.world_supply_year AS w
        JOIN (SELECT market_year, sum(production_mt) AS production_mt,
                     sum(ending_stocks_mt) AS ending_stocks_mt,
                     sum(domestic_consumption_mt) AS domestic_consumption_mt
              FROM serving.supply_balance GROUP BY market_year) AS s USING (market_year)
        WHERE w.production_mt IS DISTINCT FROM s.production_mt
           OR w.ending_stocks_mt IS DISTINCT FROM s.ending_stocks_mt
           OR w.domestic_consumption_mt IS DISTINCT FROM s.domestic_consumption_mt
        ORDER BY 1)

    UNION ALL SELECT 'world_supply_year: every market year in supply_balance is present', ARRAY(
        SELECT DISTINCT market_year FROM serving.supply_balance
        EXCEPT SELECT market_year FROM serving.world_supply_year
        ORDER BY 1)

    UNION ALL SELECT 'world_supply_year: producer split adds up to production', ARRAY(
        SELECT market_year FROM serving.world_supply_year
        WHERE us_production_mt + iran_production_mt + turkiye_production_mt + other_production_mt
              IS DISTINCT FROM production_mt
        ORDER BY 1)

    -- importer_year -------------------------------------------------------------

    UNION ALL SELECT 'importer_year: imports add up to exporter_year exports', ARRAY(
        SELECT e.year::text
        FROM (SELECT year, sum(export_mt) AS mt FROM serving.exporter_year GROUP BY year) AS e
        FULL JOIN (SELECT year, sum(import_mt) AS mt FROM serving.importer_year GROUP BY year) AS i
          USING (year)
        WHERE abs(COALESCE(e.mt, 0) - COALESCE(i.mt, 0)) > 0.001
        ORDER BY 1)

    UNION ALL SELECT 'importer_year: shares add up to 1 each year', ARRAY(
        SELECT year::text FROM serving.importer_year
        GROUP BY year
        HAVING sum(import_mt) > 0 AND abs(sum(share_of_world_imports) - 1) > 1e-9
        ORDER BY 1)

    -- world_trade_year ----------------------------------------------------------

    UNION ALL SELECT 'world_trade_year: volumes equal exporter_year totals', ARRAY(
        SELECT w.year::text FROM serving.world_trade_year AS w
        JOIN (SELECT year, sum(export_mt) AS mt,
                     sum(export_mt) FILTER (WHERE role = 'producer') AS producer_mt
              FROM serving.exporter_year GROUP BY year) AS e USING (year)
        WHERE w.world_export_mt IS DISTINCT FROM e.mt
           OR w.producer_export_mt IS DISTINCT FROM e.producer_mt
        ORDER BY 1)

    UNION ALL SELECT 'world_trade_year: HHI and shares are in range', ARRAY(
        SELECT year::text FROM serving.world_trade_year
        WHERE producer_hhi NOT BETWEEN 0 AND 10000
           OR importer_hhi NOT BETWEEN 0 AND 10000
           OR reexport_share NOT BETWEEN 0 AND 1
           OR priced_export_share NOT BETWEEN 0 AND 1
        ORDER BY 1)

    -- price_model_features ------------------------------------------------------

    UNION ALL SELECT 'price_model_features: target is the next row''s baseline price', ARRAY(
        SELECT a.country_name || ' ' || a.feature_year
        FROM serving.price_model_features AS a
        JOIN serving.price_model_features AS b
          ON b.m49 = a.m49 AND b.feature_year = a.feature_year + 1
        WHERE a.target_price_usd_per_kg IS DISTINCT FROM b.producer_price_usd_per_kg
        ORDER BY 1)

    UNION ALL SELECT 'price_model_features: training rows have a target and every feature', ARRAY(
        SELECT country_name || ' ' || feature_year FROM serving.price_model_features
        WHERE is_training_row
          AND (target_price_usd_per_kg IS NULL OR producer_price_usd_per_kg IS NULL
               OR production_mt IS NULL OR ending_stocks_mt IS NULL OR export_mt IS NULL)
        ORDER BY 1)

    -- market_events (category and source URL are enforced by the table's CHECK constraints) ------

    UNION ALL SELECT 'market_events: every event country is in dim_country', ARRAY(
        SELECT e.year || ' ' || e.m49 FROM serving.market_events AS e
        WHERE e.m49 IS NOT NULL AND NOT EXISTS (SELECT 1 FROM serving.dim_country AS d WHERE d.m49 = e.m49)
        ORDER BY 1)

    UNION ALL SELECT 'market_events: every event falls within the years the data covers', ARRAY(
        SELECT year || ' ' || event FROM serving.market_events
        WHERE year < (SELECT min(year) FROM serving.world_trade_year)
           OR year > (SELECT max(left(report_month, 4)::integer) FROM serving.us_shipments_monthly)
        ORDER BY 1)
)
SELECT
    check_name,
    CASE WHEN cardinality(failures) = 0 THEN 'pass' ELSE 'FAIL' END AS status,
    cardinality(failures) AS failures,
    failures[1:5] AS examples
FROM checks
ORDER BY cardinality(failures) = 0, check_name;  -- failures first
