-- Every loaded source snapshot and its download date (Data explorer, Layers tab).
SELECT 'USDA PSD' AS dataset, snapshot_id, manifest ->> 'retrieved_on' AS retrieved_on
FROM raw.usda_psd_snapshots
UNION ALL SELECT 'FAOSTAT trade', snapshot_id, manifest ->> 'retrieved_on' FROM raw.fao_trade_snapshots
UNION ALL SELECT 'FAOSTAT prices', snapshot_id, manifest ->> 'retrieved_on' FROM raw.fao_prices_snapshots
UNION ALL SELECT 'ACP', string_agg(report_month, ', ' ORDER BY report_month), max(report_month)
FROM raw.acp_reports
ORDER BY 1, 3;
