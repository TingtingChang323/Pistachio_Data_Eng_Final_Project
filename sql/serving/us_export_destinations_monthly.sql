-- serving.us_export_destinations_monthly: where US pistachio exports went each month,
-- one row per report month, destination, and product form.
--
-- Source: ACP monthly export destination report, 2025-09 to 2026-10. These rows split the
-- month's export shipments by destination, so for each month and product form they add up to
-- serving.us_shipments_monthly (flow = export, period_type = monthly). Never add the two tables.
--
-- Columns
--   region           ACP's region heading, e.g. Asia or Europe.
--   acp_destination  destination as printed. destination_type = 'country' rows map to
--                    serving.dim_country (m49, country_name, analysis_group); 'other_region' rows
--                    such as "Other Asia" have no country and keep m49 NULL.
--   value_status     reported, or inferred_zero for a blank cell set to zero after ACP's row and
--                    region totals reconciled.
--   crop_month, product_form, quantity_lb, quantity_mt: as in us_shipments_monthly.sql.
--   ACP's "total" product form is left out.

DROP TABLE IF EXISTS serving.us_export_destinations_monthly;

CREATE TABLE serving.us_export_destinations_monthly AS
SELECT
    d.report_month,
    d.crop_year,
    (split_part(d.report_month, '-', 2)::int + 3) % 12 + 1 AS crop_month,
    d.region_raw AS region,
    d.destination_raw AS acp_destination,
    d.destination_type,
    country.m49,
    country.country_name,
    country.analysis_group,
    d.product_form,
    d.quantity_lb,
    round(d.quantity_lb * 0.45359237 / 1000, 3) AS quantity_mt,
    d.value_status,
    d.source_file
FROM clean.acp_export_destinations AS d
LEFT JOIN serving.dim_country AS country
  ON d.destination_type = 'country' AND country.acp_name = d.destination_raw
WHERE d.product_form <> 'total';

ALTER TABLE serving.us_export_destinations_monthly
    ADD PRIMARY KEY (report_month, region, acp_destination, product_form);
