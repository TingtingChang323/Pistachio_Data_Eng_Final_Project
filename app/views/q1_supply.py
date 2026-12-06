"""Q1 · Supply: weather shocks against the world balance."""

import altair as alt
import streamlit as st

import charts
import components
from src.analysis import figures, loaders, q1_supply

MIN_YEARS = 3
SUPPLY_MEASURES = {"available_supply_mt": "Available supply", "beginning_stocks_mt": "Beginning stocks",
                   "ending_stocks_mt": "Ending stocks"}

ws = loaders.world_supply()
events = loaders.market_events()
inventory = loaders.us_inventory()
summary = q1_supply.summarize(ws, events, inventory)

components.page_header("Q1", "Supply", "Did weak harvests lead to tighter global supplies?",
                       "supply_banner")
components.answer_card(summary.headline)
components.kpi_row(summary.kpis)
charts.show(figures.production_by_producer(ws, events),
            ws[["market_year", "us_production_mt", "iran_production_mt", "turkiye_production_mt",
                "other_production_mt", "production_mt"]])
components.section("Key insights")
components.key_insights(summary.insights, summary.implication)

evidence, explore, method = st.tabs(["Evidence", "Explore the years", "Data & method"])

with evidence:
    components.section("Weather shocks and the world balance",
                       "Change from the previous market year. Offset: the other producers' extra harvest as a "
                       "share of the shocked producer's loss.")
    components.emphasized_table(summary, q1_supply.SHOCK_TABLE)
    left, right = st.columns(2, gap="large")
    with left:
        long = ws.melt(id_vars="label", value_vars=list(SUPPLY_MEASURES), var_name="measure", value_name="mt")
        long["measure"] = long.measure.map(SUPPLY_MEASURES)
        charts.show(charts.lines(long, "label", "mt", "measure", "Stocks cushion the supply", "Metric tons",
                                 scale=charts.color_scale(list(SUPPLY_MEASURES.values()), {})))
    with right:
        receipts = (inventory[inventory.inventory_item == "crop_receipts"].groupby("report_month", as_index=False)
                    .quantity_mt.sum())
        charts.show(charts.bars(receipts, "report_month", "quantity_mt", "California crop receipts to date (ACP)",
                                "Metric tons, product weight"), receipts)

with explore:
    years = ws.market_year_start.astype(int).tolist()
    start, end = st.select_slider("Market years", options=years, value=(years[0], years[-1]),
                                  format_func=figures.market_year_label)
    window = ws[(ws.market_year_start >= start) & (ws.market_year_start <= end)]
    if len(window) < MIN_YEARS:
        st.warning(f"Pick at least {MIN_YEARS} market years.")
    else:
        group_scale = charts.color_scale(list(charts.GROUP_COLORS), charts.GROUP_COLORS)
        left, right = st.columns(2, gap="large")
        with left:
            charts.show(charts.bars(window, "label", "stocks_to_use_pct", "Stocks-to-use by market year",
                                    "Ending stocks as % of consumption", color="group_label", fmt=".1f",
                                    scale=group_scale,
                                    tooltip_fields=[alt.Tooltip("label", title="Market year"),
                                                    alt.Tooltip("stocks_to_use_pct:Q", title="Stocks-to-use (%)",
                                                                format=".1f"),
                                                    alt.Tooltip("group_label", title="Group")]))
        with right:
            charts.show(charts.scatter(
                window, "production_mt", "ending_stocks_mt", "group_label", "Production vs ending stocks",
                "Production (t)", "Ending stocks (t)", label="label", y_fmt="~s", scale=group_scale,
                tooltip_fields=[alt.Tooltip("label", title="Market year"),
                                alt.Tooltip("production_mt:Q", title="Production (t)", format=",.0f"),
                                alt.Tooltip("ending_stocks_mt:Q", title="Ending stocks (t)", format=",.0f")]))
        median = window.production_median_mt.iloc[0]
        st.caption(f"High and low years split at the median production of {median:,.0f} t, "
                   "computed over all market years.")

with method:
    components.units_note()
    components.section("High vs low production years",
                       "The comparison promised in Milestone 2. Production grew about "
                       f"{summary.metrics['trend_growth']:.0f}% a year, so low years cluster early in the period.")
    st.dataframe(summary.tables[q1_supply.HIGH_LOW_TABLE].style.format("{:,.1f}"), width="stretch")
    components.section("Definitions")
    st.markdown("- **Sources:** USDA PSD world balance (metric tons, in-shell); ACP monthly reports for California.\n"
                "- **Available supply** = beginning stocks + production. Imports are left out because at world "
                "level they are someone else's exports.\n"
                "- **Shock year:** the market year whose harvest the event damaged (an event in calendar year t "
                "maps to market year t/t+1).\n"
                "- **Outside events** come from `serving.market_events`, each with a cited source.")
    st.dataframe(ws, hide_index=True, width="stretch")

components.limitations(summary)
