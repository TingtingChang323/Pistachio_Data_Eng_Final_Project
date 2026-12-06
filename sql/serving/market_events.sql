-- serving.market_events: dated outside events (weather, trade policy, consumer trends) that the
-- analysis lines up with the data. One row per event, curated in data/external/market_events.csv;
-- every row cites its source.
--
-- m49 is the country where the event happened; NULL for a world-wide event. It is not a foreign
-- key, because dim_country is dropped and rebuilt first; serving_checks.sql checks the mapping.
-- The \copy path is relative to the repository root, where src/common/database.py runs psql.

DROP TABLE IF EXISTS serving.market_events;

CREATE TABLE serving.market_events (
    year        integer NOT NULL,
    m49         text,
    category    text    NOT NULL CHECK (category IN ('weather', 'policy', 'consumer')),
    label       text    NOT NULL,  -- short name for headlines and chart marks
    event       text    NOT NULL,
    source_name text    NOT NULL,
    source_url  text    NOT NULL CHECK (source_url LIKE 'https://%')
);

\copy serving.market_events FROM 'data/external/market_events.csv' WITH (FORMAT csv, HEADER true)
