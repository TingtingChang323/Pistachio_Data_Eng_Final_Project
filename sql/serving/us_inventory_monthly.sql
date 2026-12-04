-- serving.us_inventory_monthly: the US pistachio inventory account from the ACP monthly reports,
-- one row per report month, inventory item, and product form.
--
-- Source: ACP report page 1, 2025-09 to 2026-10. Each report restates the crop year so far:
--   carryover                       stock left from the previous crop year (as_of_date = Aug 31)
--   + crop_receipts                 current crop received from growers, crop year to date
--   = gross_inventory
--   + inshell_shrinkage, shelling_adjustments, other_adjustments   (signed; can be negative)
--   = adjusted_inventory
--   - total_shipments               domestic_shipments + export_shipments, crop year to date
--                                   (the same figures as ytd rows in us_shipments_monthly)
--   = estimated_marketable_inventory  stock still available to sell (as_of_date = month end)
-- These identities hold for each product form. Only carryover and estimated_marketable_inventory
-- are point-in-time stocks with an as_of_date; the other items are crop-year-to-date flows.
-- Blank cells in the PDF have no row (an adjustment ACP did not print), so treat a missing
-- item as zero when applying the identities.
--
-- Columns: crop_month, product_form, quantity_lb, quantity_mt as in us_shipments_monthly.sql.
-- ACP's "total" product form is left out; the identities do not hold for it.

DROP TABLE IF EXISTS serving.us_inventory_monthly;

CREATE TABLE serving.us_inventory_monthly AS
SELECT
    report_month,
    crop_year,
    (split_part(report_month, '-', 2)::int + 3) % 12 + 1 AS crop_month,
    inventory_item,
    as_of_date,
    product_form,
    quantity_lb,
    round(quantity_lb * 0.45359237 / 1000, 3) AS quantity_mt,
    source_file
FROM clean.acp_inventory
WHERE product_form <> 'total';

ALTER TABLE serving.us_inventory_monthly
    ADD PRIMARY KEY (report_month, inventory_item, product_form);
