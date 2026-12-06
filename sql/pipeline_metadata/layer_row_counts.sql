-- Row count of every table in the raw, clean and serving schemas (Data explorer, Layers tab).
SELECT CASE t.table_schema WHEN 'raw' THEN 'bronze (raw)' WHEN 'clean' THEN 'silver (clean)'
            ELSE 'gold (serving)' END AS layer,
       t.table_schema || '.' || t.table_name AS table_name,
       (xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I.%I',
              t.table_schema, t.table_name), false, true, '')))[1]::text::bigint AS row_count
FROM information_schema.tables AS t
WHERE t.table_schema IN ('raw', 'clean', 'serving')
ORDER BY t.table_schema = 'serving', t.table_schema = 'clean', t.table_name;
