"""Q3 · Prices: how volumes, export unit values and grower prices move together."""

import altair as alt
import streamlit as st

import charts
import components
from src.analysis import figures, loaders, q3_prices

wt = loaders.world_trade()
ex = loaders.exporter_year()
summary = q3_prices.summarize(wt, ex, loaders.market_events())
shocks = summary.tables[q3_prices.SHOCK_TABLE]

components.page_header("Q3", "Prices", "How do trade volumes relate to unit values and producer prices?",
                       "prices_banner")
components.answer_card(summary.headline)
components.kpi_row(summary.kpis)
charts.show(figures.shock_price_response(shocks), shocks)
components.section("Key insights")
components.key_insights(summary.insights, summary.implication)

evidence, explore, method = st.tabs(["Evidence", "Explore exporters", "Data & method"])

with evidence:
    components.section("Prices around weather shocks",
                       "Percent change from the year before, in the shock year and the year after.")
    components.emphasized_table(summary, q3_prices.SHOCK_TABLE)
    components.section("Do the prices move together, year to year?",
                       "Correlations of yearly log changes, so prices that merely trend together do not look "
                       "linked. n = number of year pairs.")
    components.emphasized_table(summary, q3_prices.EXPORTER_TABLE)

with explore:
    producers = ex[ex.role == "producer"].groupby("name").export_mt.sum().sort_values(ascending=False).index
    picked = st.multiselect("Exporters", sorted(ex.name.unique()),
                            default=[p for p in q3_prices.MAIN_PRODUCERS if p in producers])
    if picked:
        sel = ex[ex.name.isin(picked) & (ex.export_mt > 0)]
        scale = charts.color_scale(picked, {k: v for k, v in charts.PRODUCER_COLORS.items() if k != "Other"})
        left, right = st.columns(2, gap="large")
        with left:
            charts.show(charts.lines(sel, "year", "unit_value_usd_per_kg", "name", "Export unit value",
                                     "US$ per kg", scale=scale, fmt="$.2f", legend_title="Exporter"))
        with right:
            priced = sel.dropna(subset=["producer_price_usd_per_kg"])
            if priced.empty:
                st.info("No FAOSTAT producer prices for the selected exporters.")
            else:
                charts.show(charts.lines(priced, "year", "producer_price_usd_per_kg", "name", "Grower price",
                                         "US$ per kg", scale=scale, fmt="$.2f", legend_title="Exporter"))
        charts.show(charts.scatter(
            sel, "export_mt", "unit_value_usd_per_kg", "name", "Export volume vs unit value, one dot per exporter-year",
            "Exports (t)", "Unit value (US$/kg)", scale=scale, y_fmt="$.2f",
            tooltip_fields=[alt.Tooltip("name", title="Exporter"), alt.Tooltip("year", title="Year"),
                            alt.Tooltip("export_mt:Q", title="Exports (t)", format=",.0f"),
                            alt.Tooltip("unit_value_usd_per_kg:Q", title="Unit value", format="$.2f"),
                            alt.Tooltip("value_basis", title="Value basis")]),
            sel[["name", "year", "export_mt", "export_kusd", "unit_value_usd_per_kg", "producer_price_usd_per_kg",
                 "price_gap_usd_per_kg", "share_of_producer_exports_mt", "source_side", "value_basis"]])

with method:
    components.units_note()
    components.section("World totals", "All producers together. Two panels rather than two y-axes: volume and "
                                       "price share the year axis only.")
    left, right = st.columns(2, gap="large")
    with left:
        charts.show(charts.bars(wt, "year", "producer_export_mt", "Producer export volume", "Metric tons"))
    with right:
        long = wt.melt(id_vars="year", value_vars=["producer_unit_value_usd_per_kg",
                                                   "weighted_producer_price_usd_per_kg"],
                       var_name="measure", value_name="usd")
        names = {"producer_unit_value_usd_per_kg": "Export unit value",
                 "weighted_producer_price_usd_per_kg": "Grower price (export-weighted)"}
        long["measure"] = long.measure.map(names)
        charts.show(charts.lines(long.dropna(), "year", "usd", "measure", "Export unit value vs grower price",
                                 "US$ per kg", fmt="$.2f", scale=charts.color_scale(list(names.values()), {})))
    d = wt.dropna(subset=["producer_export_mt_yoy_pct"])
    charts.show(charts.scatter(
        d.assign(series="Year-on-year change"), "producer_export_mt_yoy_pct", "producer_unit_value_yoy_pct",
        "series", f"Yearly change: export volume vs unit value (r = {summary.metrics['r_yoy']:.2f})",
        "Volume change (%)", "Unit value change (%)", label="year", x_fmt="+.0f", y_fmt="+.0f", legend=False,
        tooltip_fields=[alt.Tooltip("year", title="Year"),
                        alt.Tooltip("producer_export_mt_yoy_pct:Q", title="Volume change (%)", format="+.1f"),
                        alt.Tooltip("producer_unit_value_yoy_pct:Q", title="Unit value change (%)", format="+.1f")]),
        d[["year", "producer_export_mt", "producer_export_mt_yoy_pct", "producer_unit_value_usd_per_kg",
           "producer_unit_value_yoy_pct"]])
    components.section("Definitions")
    st.markdown("- **Export unit value** = export value / quantity (US$/kg), FAOSTAT in-shell trade.\n"
                "- **Grower price** = FAOSTAT producer (farm-gate) price, US$/kg.\n"
                "- The gap between them covers processing, marketing, freight and product mix, not profit.\n"
                "- **Weather shocks** come from `serving.market_events`, each with a cited source.")

components.limitations(summary)
