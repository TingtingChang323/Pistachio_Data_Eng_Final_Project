-- Period and row count covered by each source in the serving tables (Overview page).
SELECT 'USDA PSD' AS source, min(market_year) || ' to ' || max(market_year) AS coverage,
       count(*) AS rows FROM serving.supply_balance
UNION ALL SELECT 'FAOSTAT trade', min(year) || ' to ' || max(year), count(*) FROM serving.trade_flows
UNION ALL SELECT 'FAOSTAT producer prices', min(year) || ' to ' || max(year), count(*)
       FROM serving.exporter_year WHERE producer_price_usd_per_kg IS NOT NULL
UNION ALL SELECT 'ACP monthly reports', min(report_month) || ' to ' || max(report_month), count(*)
       FROM serving.us_shipments_monthly;
