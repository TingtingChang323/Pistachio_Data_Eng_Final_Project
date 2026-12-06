-- Cross-report consistency checks for the ACP clean tables.
-- Each report is validated on its own by src/acp/clean.py; these checks compare reports with each other.
-- Read-only. Run: psql -X -v ON_ERROR_STOP=1 -f sql/quality_checks/acp_checks.sql
-- A check passes when mismatched = 0. Mismatches are listed after the summary.

CREATE TEMP VIEW acp_check_results AS
WITH shipments AS (
    SELECT report_month, crop_year, flow, product_form, period_type, quantity_lb
    FROM clean.acp_shipments
),

-- 1. Year-to-date roll-forward: YTD(month) = YTD(previous month) + monthly(month).
--    The first month of a crop year (September) has no previous month, so YTD = monthly.
ytd_rollforward AS (
    SELECT
        'ytd_rollforward'::text AS check_name,
        cur.report_month,
        cur.flow || ' / ' || cur.product_form AS detail,
        COALESCE(prev.quantity_lb, 0) + mon.quantity_lb AS expected_lb,
        cur.quantity_lb AS reported_lb,
        prev.quantity_lb IS NULL AND right(cur.report_month, 2) <> '09' AS missing_previous_month
    FROM shipments cur
    JOIN shipments mon
      ON mon.report_month = cur.report_month AND mon.flow = cur.flow
     AND mon.product_form = cur.product_form AND mon.period_type = 'monthly'
    LEFT JOIN shipments prev
      ON prev.crop_year = cur.crop_year AND prev.flow = cur.flow
     AND prev.product_form = cur.product_form AND prev.period_type = 'ytd'
     AND prev.report_month = to_char(to_date(cur.report_month, 'YYYY-MM') - interval '1 month', 'YYYY-MM')
    WHERE cur.period_type = 'ytd'
),

-- 2. Inventory continuity: a crop year's carryover equals the estimated marketable
--    inventory reported at the end of the previous crop year (August report).
carryover AS (
    SELECT
        'carryover_continuity'::text AS check_name,
        sep.report_month,
        sep.product_form AS detail,
        aug.quantity_lb AS expected_lb,
        sep.quantity_lb AS reported_lb,
        false AS missing_previous_month
    FROM clean.acp_inventory sep
    JOIN clean.acp_inventory aug
      ON aug.inventory_item = 'estimated_marketable_inventory'
     AND aug.as_of_date = sep.as_of_date
     AND aug.product_form = sep.product_form
    WHERE sep.inventory_item = 'carryover'
      AND right(sep.report_month, 2) = '09'
),

-- 3. Prior-year comparatives: the previous crop year's figures printed in a report
--    should equal what the report from twelve months earlier published.
--    Differences mean ACP revised the earlier figures.
comparatives AS (
    SELECT
        r.report_month,
        r.payload ->> 'flow' AS flow,
        r.payload ->> 'period_type' AS period_type,
        form.key AS product_form,
        -- PDF weights use thousands separators and parentheses for negatives.
        CASE WHEN form.value LIKE '(%'
             THEN -replace(trim(BOTH '()' FROM form.value), ',', '')::bigint
             ELSE replace(form.value, ',', '')::bigint
        END AS quantity_lb
    FROM raw.acp_shipments r
    JOIN raw.acp_reports rep ON rep.report_month = r.report_month
    CROSS JOIN LATERAL jsonb_each_text(r.payload -> 'cells') AS form
    WHERE r.payload ->> 'source_crop_year' =
          (split_part(rep.manifest ->> 'crop_year', '/', 1)::int - 1) || '/' || split_part(rep.manifest ->> 'crop_year', '/', 1)
      AND form.value IS NOT NULL
),
prior_year AS (
    SELECT
        'prior_year_comparative'::text AS check_name,
        c.report_month,
        c.flow || ' ' || c.period_type || ' / ' || c.product_form AS detail,
        earlier.quantity_lb AS expected_lb,
        c.quantity_lb AS reported_lb,
        false AS missing_previous_month
    FROM comparatives c
    JOIN shipments earlier
      ON earlier.report_month = to_char(to_date(c.report_month, 'YYYY-MM') - interval '12 months', 'YYYY-MM')
     AND earlier.flow = c.flow AND earlier.period_type = c.period_type
     AND earlier.product_form = c.product_form
)

SELECT * FROM ytd_rollforward
UNION ALL SELECT * FROM carryover
UNION ALL SELECT * FROM prior_year;

\echo 'Summary'
SELECT
    check_name,
    count(*) AS compared,
    count(*) FILTER (WHERE expected_lb IS DISTINCT FROM reported_lb AND NOT missing_previous_month) AS mismatched,
    count(*) FILTER (WHERE missing_previous_month) AS skipped_no_previous_month,
    min(report_month) || ' .. ' || max(report_month) AS report_months
FROM acp_check_results
GROUP BY check_name
ORDER BY check_name;

\echo 'Mismatches'
SELECT check_name, report_month, detail, expected_lb, reported_lb, reported_lb - expected_lb AS difference_lb
FROM acp_check_results
WHERE expected_lb IS DISTINCT FROM reported_lb AND NOT missing_previous_month
ORDER BY check_name, report_month, detail;
