-- serving.us_shipments_monthly: US pistachio industry shipments from the ACP monthly reports,
-- one row per report month, period, flow, and product form.
--
-- Source: Administrative Committee for Pistachios (California, Arizona, New Mexico), report
-- months 2025-09 to 2026-10. Quantities only; ACP publishes no values or prices.
--
-- Columns
--   crop_year     September to August, e.g. 2025/2026.
--   crop_month    1 = September ... 12 = August, to compare the same point in different crop years.
--   period_type   monthly = shipments in the report month; ytd = September through the report month.
--                 Never add monthly and ytd rows together.
--   flow          domestic or export. ACP's domestic + export total is left out; add the two flows.
--   product_form  open_inshell, closed_shell, shelling_stock, or kernels. ACP's "total" is left out
--                 because it adds in-shell weight and kernel weight, which are different bases.
--   quantity_lb   pounds as reported; quantity_mt = pounds x 0.45359237 / 1000, metric tons.
--                 Kernel weight is not converted to in-shell equivalent, so kernel tons are not
--                 comparable with USDA PSD in-shell tons.

DROP TABLE IF EXISTS serving.us_shipments_monthly;

CREATE TABLE serving.us_shipments_monthly AS
SELECT
    report_month,
    crop_year,
    (split_part(report_month, '-', 2)::int + 3) % 12 + 1 AS crop_month,
    period_type,
    flow,
    product_form,
    quantity_lb,
    round(quantity_lb * 0.45359237 / 1000, 3) AS quantity_mt,
    source_file
FROM clean.acp_shipments
WHERE flow <> 'total'
  AND product_form <> 'total';

ALTER TABLE serving.us_shipments_monthly
    ADD PRIMARY KEY (report_month, period_type, flow, product_form);
