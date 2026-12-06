import altair as alt
import streamlit as st

import charts
import components
from src.analysis import loaders, q2_demand

st.title("Q2 · How have consumption and trade patterns changed?")

ws = loaders.world_supply()
wt = loaders.world_trade()
im = loaders.importer_year()
summary = q2_demand.summarize(ws, wt, im, loaders.market_events())
st.info(summary.headline)

tab_world, tab_importers, tab_us = st.tabs(["World consumption & exports", "Importers", "US shipments"])

with tab_world:
    long = ws.melt(id_vars="label", value_vars=["domestic_consumption_mt", "exports_mt"],
                   var_name="measure", value_name="mt")
    long["measure"] = long.measure.map({"domestic_consumption_mt": "Consumption", "exports_mt": "Exports"})
    charts.show(charts.lines(long, "label", "mt", "measure", "World consumption and exports (USDA PSD)",
                             "Metric tons, in-shell", scale=charts.color_scale(["Consumption", "Exports"], {})))

    sb = loaders.table("supply_balance")
    sb = sb[~sb.is_all_zero]
    top = sb.groupby("analysis_group").domestic_consumption_mt.sum().nlargest(5).index.tolist()
    sb["group"] = sb.analysis_group.where(sb.analysis_group.isin(top), "Other").map(loaders.short)
    cons = sb.groupby(["market_year", "group"], as_index=False).domestic_consumption_mt.sum()
    order = [loaders.short(g) for g in top] + ["Other"]
    cons["stack_order"] = cons.group.map(order.index)
    charts.show(alt.Chart(cons).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("market_year:O", title="", axis=alt.Axis(labelAngle=-45)),
        y=alt.Y("domestic_consumption_mt:Q", title="Metric tons", stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color("group:N", title="", sort=order,
                        scale=charts.color_scale(order, {"United States": charts.BLUE, "Iran": charts.ORANGE,
                                                         "Türkiye": charts.AQUA, "Other": charts.GRAY})),
        order=alt.Order("stack_order:Q"),
        tooltip=[alt.Tooltip("market_year", title="Market year"), alt.Tooltip("group", title="Consumer"),
                 alt.Tooltip("domestic_consumption_mt:Q", title="Consumption (t)", format=",.0f")],
    ).properties(title="Consumption by largest consumers", height=340),
        cons.pivot(index="market_year", columns="group", values="domestic_consumption_mt").reset_index())

    long = wt.melt(id_vars="year", value_vars=["producer_export_mt", "reexporter_export_mt"],
                   var_name="measure", value_name="mt")
    long["measure"] = long.measure.map({"producer_export_mt": "Producers", "reexporter_export_mt": "Re-exporters"})
    charts.show(charts.lines(long, "year", "mt", "measure", "In-shell exports by exporter role (FAOSTAT)",
                             "Metric tons", scale=charts.color_scale(["Producers", "Re-exporters"], {})))

with tab_importers:
    year_range = (int(im.year.min()), int(im.year.max()))
    leaders = (im[im.year >= year_range[1] - 4].groupby("name").import_mt.sum().nlargest(8).index.tolist())
    picked = st.multiselect("Importers", sorted(im.name.unique()), default=leaders[:5])
    if picked:
        sel = im[im.name.isin(picked)].copy()
        sel["share_pct"] = sel.share_of_world_imports * 100
        charts.show(charts.lines(sel, "year", "share_pct", "name", "Share of world imports", "Percent",
                                 scale=charts.color_scale(picked, {}), fmt=".1f", legend_title="Importer"))
    year = st.slider("Year", *year_range, value=year_range[1])
    view = im[im.year == year].nsmallest(20, "import_rank")
    charts.show(charts.bars(view, "name", "import_mt", f"Top 20 importers in {year}", "Metric tons",
                            horizontal=True, sort="-x",
                            tooltip_fields=[alt.Tooltip("name", title="Importer"),
                                            alt.Tooltip("import_mt:Q", title="Imports (t)", format=",.0f"),
                                            alt.Tooltip("share_of_world_imports:Q", title="Share", format=".1%"),
                                            alt.Tooltip("top_supplier_name", title="Main supplier"),
                                            alt.Tooltip("top_supplier_share:Q", title="Main supplier share",
                                                        format=".0%")], height=480),
                view[["import_rank", "name", "import_mt", "share_of_world_imports", "from_us_mt", "from_iran_mt",
                      "from_turkiye_mt", "from_other_mt", "top_supplier_name", "import_mt_yoy_pct"]])
    conc = wt[["year", "importer_hhi", "producer_hhi"]].melt(id_vars="year", var_name="measure", value_name="hhi")
    conc["measure"] = conc.measure.map({"importer_hhi": "Importers", "producer_hhi": "Producers (exporters)"})
    charts.show(charts.lines(conc, "year", "hhi", "measure", "Market concentration (HHI, 0-10,000)", "HHI",
                             scale=charts.color_scale(["Producers (exporters)", "Importers"], {}), fmt=",.0f"))
    st.caption("Above 2,500 counts as highly concentrated. Exports are concentrated in a few growers; "
               "imports are spread over many buyers.")
    st.markdown(f"**{q2_demand.IMPORTER_TABLE}**")
    st.dataframe(summary.tables[q2_demand.IMPORTER_TABLE], hide_index=True, width="stretch")

with tab_us:
    sh = loaders.us_shipments()
    dest = loaders.us_export_destinations()
    us = q2_demand.summarize_us_shipments(sh, dest)
    for line in us.findings:
        st.markdown(f"- {line}")
    sh["form"] = sh.product_form.map(charts.FORM_NAMES)
    flow = st.radio("Flow", ["export", "domestic"], horizontal=True, format_func=str.title)
    monthly = sh[(sh.period_type == "monthly") & (sh.flow == flow)]
    form_order = list(charts.FORM_NAMES.values())
    charts.show(alt.Chart(monthly).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("report_month:O", title="", axis=alt.Axis(labelAngle=-45)),
        y=alt.Y("quantity_mt:Q", title="Metric tons (product weight)", stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color("form:N", title="", sort=form_order, scale=charts.color_scale(form_order, {})),
        tooltip=[alt.Tooltip("report_month", title="Month"), alt.Tooltip("form", title="Form"),
                 alt.Tooltip("quantity_mt:Q", title="Shipped (t)", format=",.0f")],
    ).properties(title=f"US {flow} shipments by product form, monthly", height=340),
        monthly.pivot(index="report_month", columns="form", values="quantity_mt").reset_index())

    crop_years = sorted(dest.crop_year.unique(), reverse=True)
    cy = st.selectbox("Crop year", crop_years)
    d = dest[(dest.crop_year == cy)]
    by_region = d.groupby("region", as_index=False).quantity_mt.sum().sort_values("quantity_mt", ascending=False)
    by_country = (d[d.destination_type == "country"].groupby("acp_destination", as_index=False).quantity_mt.sum()
                  .nlargest(15, "quantity_mt"))
    left, right = st.columns(2)
    with left:
        charts.show(charts.bars(by_region, "region", "quantity_mt", f"US exports by region, {cy} to date",
                                "Metric tons", horizontal=True, sort="-x"), by_region)
    with right:
        charts.show(charts.bars(by_country, "acp_destination", "quantity_mt", f"Top 15 destinations, {cy} to date",
                                "Metric tons", horizontal=True, sort="-x", height=420), by_country)

st.subheader("Findings")
components.bullet_list(summary.findings)
components.limitations(summary)
