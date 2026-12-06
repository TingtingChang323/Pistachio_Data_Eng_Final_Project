-- Columns of every raw, clean and serving table (Data explorer, Tables tab).
SELECT table_schema, table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema IN ('raw', 'clean', 'serving')
ORDER BY table_schema, table_name, ordinal_position;
