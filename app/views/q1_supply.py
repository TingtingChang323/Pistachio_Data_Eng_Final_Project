import altair as alt
import pandas as pd
import streamlit as st

import charts
from src.analysis import loaders, q1_supply

st.title("Q1 · Did weak harvests lead to tighter global supplies?")
st.caption("World balance from USDA PSD (metric tons, in-shell). Available supply = beginning stocks + "
           "production; imports are left out because at world level they are someone else's exports.")

full = loaders.world_supply()
years = full.market_year_start.astype(int).tolist()
start, end = st.select_slider("Market years", options=years, value=(years[0], years[-1]),
                              format_func=lambda y: f"{y}/{str(y + 1)[2:]}")
ws = full[(full.market_year_start >= start) & (full.market_year_start <= end)]
summary = q1_supply.summarize(ws)

st.info(summary.headline)
c = st.columns(3)
c[0].metric("Production vs ending stocks", f"r = {summary.metrics['r_stocks']:.2f}")
c[1].metric("Production vs stocks-to-use", f"r = {summary.metrics['r_stu']:.2f}")
c[2].metric(f"Stocks-to-use {summary.metrics['latest_year']}", f"{summary.metrics['latest_stu']:.1f}%")

left, right = st.columns(2)
with left:
    median = ws.production_median_mt.iloc[0]
    bar = charts.bars(ws, "label", "production_mt", "World production by market year", "Metric tons",
                      color="group_label", scale=charts.color_scale(list(charts.GROUP_COLORS),
                                                                     charts.GROUP_COLORS),
                      tooltip_fields=[alt.Tooltip("label", title="Market year"),
                                      alt.Tooltip("production_mt:Q", title="Production (t)", format=",.0f"),
                                      alt.Tooltip("group_label", title="Group"),
                                      alt.Tooltip("production_yoy_pct:Q", title="Change (%)", format="+.1f")])
    rule = alt.Chart(pd.DataFrame({"m": [median]})).mark_rule(strokeDash=[4, 4], color=charts.GRAY).encode(
        y="m:Q", tooltip=[alt.Tooltip("m:Q", title="Median (t)", format=",.0f")])
    charts.show(bar + rule)
    st.caption("Median is computed over all market years in the table, so the split is fixed "
               "when you narrow the range.")
with right:
    long = ws.melt(id_vars="label", value_vars=["available_supply_mt", "beginning_stocks_mt", "ending_stocks_mt"],
                   var_name="measure", value_name="mt")
    names = {"available_supply_mt": "Available supply", "beginning_stocks_mt": "Beginning stocks",
             "ending_stocks_mt": "Ending stocks"}
    long["measure"] = long.measure.map(names)
    charts.show(charts.lines(long, "label", "mt", "measure", "Available supply and stocks", "Metric tons",
                             scale=charts.color_scale(list(names.values()), {})))

left, right = st.columns(2)
with left:
    charts.show(charts.bars(ws, "label", "stocks_to_use_pct", "Tightness: ending stocks as % of consumption",
                            "Percent", color="group_label", fmt=".1f",
                            scale=charts.color_scale(list(charts.GROUP_COLORS), charts.GROUP_COLORS),
                            tooltip_fields=[alt.Tooltip("label", title="Market year"),
                                            alt.Tooltip("stocks_to_use_pct:Q", title="Stocks-to-use (%)",
                                                        format=".1f"),
                                            alt.Tooltip("group_label", title="Group")]))
with right:
    charts.show(charts.scatter(
        ws, "production_mt", "ending_stocks_mt", "group_label",
        f"Production vs ending stocks (r = {summary.metrics['r_stocks']:.2f})", "Production (t)",
        "Ending stocks (t)", label="label", y_fmt="~s",
        scale=charts.color_scale(list(charts.GROUP_COLORS), charts.GROUP_COLORS),
        tooltip_fields=[alt.Tooltip("label", title="Market year"),
                        alt.Tooltip("production_mt:Q", title="Production (t)", format=",.0f"),
                        alt.Tooltip("ending_stocks_mt:Q", title="Ending stocks (t)", format=",.0f")]))

st.subheader("Who drove production")
order = ["United States", "Iran", "Türkiye", "Other"]
prod = ws.melt(id_vars="label", value_vars=["us_production_mt", "iran_production_mt", "turkiye_production_mt",
                                            "other_production_mt"], var_name="producer", value_name="mt")
prod["producer"] = prod.producer.map(dict(zip(["us_production_mt", "iran_production_mt",
                                               "turkiye_production_mt", "other_production_mt"], order)))
charts.show(charts.stacked_area(prod, "label", "mt", "producer", "Production by producer", "Metric tons", order),
            prod.pivot(index="label", columns="producer", values="mt")[order].reset_index())

st.subheader("High vs low production years")
st.dataframe(summary.tables["High vs low production years (averages)"].style.format("{:,.1f}"),
             width="stretch")
for line in summary.findings:
    st.markdown(f"- {line}")

st.subheader("US context: ACP monthly inventory")
inv = loaders.table("us_inventory_monthly", "report_month")
inv["form"] = inv.product_form.map(charts.FORM_NAMES)
form_scale = charts.color_scale(list(charts.FORM_NAMES.values()), {})
left, right = st.columns(2)
with left:
    mkt = inv[inv.inventory_item == "estimated_marketable_inventory"]
    charts.show(charts.lines(mkt, "report_month", "quantity_mt", "form", "Marketable inventory by month",
                             "Metric tons (product weight)", scale=form_scale),
                mkt.pivot(index="report_month", columns="form", values="quantity_mt").reset_index())
with right:
    rec = (inv[inv.inventory_item == "crop_receipts"].sort_values("report_month")
           .groupby(["crop_year", "form"], as_index=False).quantity_mt.last())
    chart = alt.Chart(rec).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("crop_year:N", title=""), xOffset="form:N",
        y=alt.Y("quantity_mt:Q", title="Metric tons", axis=alt.Axis(format="~s")),
        color=alt.Color("form:N", title="", scale=form_scale),
        tooltip=[alt.Tooltip("crop_year", title="Crop year"), alt.Tooltip("form", title="Form"),
                 alt.Tooltip("quantity_mt:Q", title="Receipts (t)", format=",.0f")],
    ).properties(title="Crop receipts, latest report per crop year", height=320)
    charts.show(chart, rec)
st.caption("ACP covers 2025-09 to the latest report; a crop year still in progress shows receipts to date.")
