-- Latest download date of each source (header of the downloadable report).
SELECT 'USDA PSD' AS source, max(manifest ->> 'retrieved_on') AS retrieved_on FROM raw.usda_psd_snapshots
UNION ALL SELECT 'FAOSTAT trade', max(manifest ->> 'retrieved_on') FROM raw.fao_trade_snapshots
UNION ALL SELECT 'FAOSTAT prices', max(manifest ->> 'retrieved_on') FROM raw.fao_prices_snapshots
UNION ALL SELECT 'ACP reports', 'through ' || max(report_month) FROM raw.acp_reports;
