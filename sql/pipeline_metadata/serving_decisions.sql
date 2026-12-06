-- Records affected by each choice the serving layer makes (Data explorer, Quality tab).
-- tonnage_pct: share of all best_mt tonnage in serving.trade_flows; NULL where tonnage does not apply.
WITH flows AS (
    SELECT source_side, best_mt, importer_reported_mt,
           sum(best_mt) OVER () AS total_best_mt
    FROM serving.trade_flows
)
SELECT 'trade_flows' AS serving_table,
       'Uses the importer''s report: the exporter reported no exports that year' AS decision,
       count(*) FILTER (WHERE source_side = 'importer') AS records_affected,
       count(*) AS records_total,
       round(100 * sum(best_mt) FILTER (WHERE source_side = 'importer') / max(total_best_mt), 1) AS tonnage_pct
FROM flows
UNION ALL
SELECT 'trade_flows',
       'No best figure: the exporter reported exports but not to this partner',
       count(*) FILTER (WHERE best_mt IS NULL),
       count(*),
       round(100 * sum(importer_reported_mt) FILTER (WHERE best_mt IS NULL) / max(total_best_mt), 1)
FROM flows
UNION ALL
SELECT 'trade_flows', 'Self-trade records excluded (reporter = partner)',
       count(*) FILTER (WHERE is_self_trade), count(*), NULL
FROM clean.fao_pistachio_trade
UNION ALL
SELECT 'supply_balance', 'Geography-years reported as all zeros: kept and flagged',
       count(*) FILTER (WHERE is_all_zero), count(*), NULL
FROM serving.supply_balance
UNION ALL
SELECT 'exporter_year', 'Producer-years with exports but no FAOSTAT producer price',
       count(*) FILTER (WHERE producer_price_usd_per_kg IS NULL), count(*), NULL
FROM serving.exporter_year
WHERE role = 'producer' AND export_mt > 0
  AND year >= (SELECT min(year) FROM clean.fao_pistachio_producer_prices)
UNION ALL
SELECT 'price_model_features', 'Rows without a target or a feature: not used for training',
       count(*) FILTER (WHERE NOT is_training_row), count(*), NULL
FROM serving.price_model_features;
