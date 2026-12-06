"""Q2 · Demand and trade: consumption growth and who buys, lined up with outside events."""

import altair as alt
import streamlit as st

import charts
import components
from src.analysis import figures, loaders, palette, q2_demand

TOP_CONSUMERS = 4

ws = loaders.world_supply()
wt = loaders.world_trade()
im = loaders.importer_year()
summary = q2_demand.summarize(ws, wt, im, loaders.market_events())

components.page_header("Q2", "Demand & trade", "How have consumption and trade patterns changed?",
                       "demand_banner")
components.answer_card(summary.headline)
components.kpi_row(summary.kpis)
charts.show(figures.consumption_change(ws, loaders.market_events()),
            ws[["market_year", "domestic_consumption_mt", "consumption_yoy_pct"]])
components.section("Key insights")
components.key_insights(summary.insights, summary.implication)

evidence, importers, us_tab, method = st.tabs(["Evidence", "Explore importers", "US shipments", "Data & method"])

with evidence:
    components.section("Where the buying moved",
                       f"Average yearly imports in the first and last {q2_demand.WINDOW} years of FAOSTAT data.")
    table = summary.tables[q2_demand.IMPORTER_TABLE]
    left, right = st.columns([3, 2], gap="large")
    with left:
        charts.show(figures.importer_change(table))
    with right:
        components.emphasized_table(summary, q2_demand.IMPORTER_TABLE)
    long = wt.melt(id_vars="year", value_vars=["producer_export_mt", "reexporter_export_mt"],
                   var_name="measure", value_name="mt")
    long["measure"] = long.measure.map({"producer_export_mt": "Producers", "reexporter_export_mt": "Re-exporters"})
    charts.show(charts.lines(long, "year", "mt", "measure", "In-shell exports by exporter role (FAOSTAT)",
                             "Metric tons", scale=charts.color_scale(["Producers", "Re-exporters"], {})))

with importers:
    year_range = (int(im.year.min()), int(im.year.max()))
    leaders = im[im.year >= year_range[1] - 4].groupby("name").import_mt.sum().nlargest(5).index.tolist()
    picked = st.multiselect("Importers", sorted(im.name.unique()), default=leaders)
    if picked:
        sel = im[im.name.isin(picked)].assign(share_pct=lambda d: d.share_of_world_imports * 100)
        charts.show(charts.lines(sel, "year", "share_pct", "name", "Share of world imports", "Percent",
                                 scale=charts.color_scale(picked, {}), fmt=".1f", legend_title="Importer"))
    year = st.slider("Year", *year_range, value=year_range[1])
    view = im[im.year == year].nsmallest(20, "import_rank")
    charts.show(charts.bars(view, "name", "import_mt", f"Top 20 importers in {year}", "Metric tons",
                            horizontal=True, sort="-x", height=480,
                            tooltip_fields=[alt.Tooltip("name", title="Importer"),
                                            alt.Tooltip("import_mt:Q", title="Imports (t)", format=",.0f"),
                                            alt.Tooltip("share_of_world_imports:Q", title="Share", format=".1%"),
                                            alt.Tooltip("top_supplier_name", title="Main supplier"),
                                            alt.Tooltip("top_supplier_share:Q", title="Main supplier share",
                                                        format=".0%")]),
                view[["import_rank", "name", "import_mt", "share_of_world_imports", "from_us_mt", "from_iran_mt",
                      "from_turkiye_mt", "from_other_mt", "top_supplier_name", "import_mt_yoy_pct"]])
    conc = wt[["year", "importer_hhi", "producer_hhi"]].melt(id_vars="year", var_name="measure", value_name="hhi")
    conc["measure"] = conc.measure.map({"importer_hhi": "Importers", "producer_hhi": "Producers (exporters)"})
    charts.show(charts.lines(conc, "year", "hhi", "measure", "Market concentration (HHI, 0-10,000)", "HHI",
                             scale=charts.color_scale(["Producers (exporters)", "Importers"], {}), fmt=",.0f"))
    st.caption("Above 2,500 counts as highly concentrated. Exports are concentrated in a few growers; "
               "imports are spread over many buyers.")

with us_tab:
    sh = loaders.us_shipments()
    dest = loaders.us_export_destinations()
    components.key_insights(q2_demand.summarize_us_shipments(sh, dest).insights)
    sh["form"] = sh.product_form.map(charts.FORM_NAMES)
    flow = st.radio("Flow", ["export", "domestic"], horizontal=True, format_func=str.title)
    monthly = sh[(sh.period_type == "monthly") & (sh.flow == flow)]
    form_order = list(charts.FORM_NAMES.values())
    charts.show(alt.Chart(monthly).mark_bar(stroke=palette.SHELL, strokeWidth=2).encode(
        x=alt.X("report_month:O", title="", axis=alt.Axis(labelAngle=-45)),
        y=alt.Y("quantity_mt:Q", title="Metric tons (product weight)", stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color("form:N", title="", sort=form_order, scale=charts.color_scale(form_order, {})),
        tooltip=[alt.Tooltip("report_month", title="Month"), alt.Tooltip("form", title="Form"),
                 alt.Tooltip("quantity_mt:Q", title="Shipped (t)", format=",.0f")],
    ).properties(title=f"US {flow} shipments by product form, monthly", height=340),
        monthly.pivot(index="report_month", columns="form", values="quantity_mt").reset_index())

    crop_years = sorted(dest.crop_year.unique(), reverse=True)
    cy = st.selectbox("Crop year", crop_years)
    d = dest[dest.crop_year == cy]
    by_region = d.groupby("region", as_index=False).quantity_mt.sum().sort_values("quantity_mt", ascending=False)
    by_country = (d[d.destination_type == "country"].groupby("acp_destination", as_index=False).quantity_mt.sum()
                  .nlargest(15, "quantity_mt"))
    left, right = st.columns(2, gap="large")
    with left:
        charts.show(charts.bars(by_region, "region", "quantity_mt", f"US exports by region, {cy} to date",
                                "Metric tons", horizontal=True, sort="-x"), by_region)
    with right:
        charts.show(charts.bars(by_country, "acp_destination", "quantity_mt", f"Top 15 destinations, {cy} to date",
                                "Metric tons", horizontal=True, sort="-x", height=420), by_country)

with method:
    components.units_note()
    components.section("Consumption by largest consumers", "USDA PSD domestic consumption, in-shell.")
    sb = loaders.table("supply_balance")
    sb = sb[~sb.is_all_zero]
    top = sb.groupby("analysis_group").domestic_consumption_mt.sum().nlargest(TOP_CONSUMERS).index.tolist()
    sb["group"] = sb.analysis_group.where(sb.analysis_group.isin(top), "Other").map(loaders.short)
    cons = sb.groupby(["market_year", "group"], as_index=False).domestic_consumption_mt.sum()
    order = [loaders.short(g) for g in top] + ["Other"]
    cons["stack_order"] = cons.group.map(order.index)
    charts.show(alt.Chart(cons).mark_bar(stroke=palette.SHELL, strokeWidth=2).encode(
        x=alt.X("market_year:O", title="", axis=alt.Axis(labelAngle=-45)),
        y=alt.Y("domestic_consumption_mt:Q", title="Metric tons", stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color("group:N", title="", sort=order, scale=charts.color_scale(order)),
        order=alt.Order("stack_order:Q"),
        tooltip=[alt.Tooltip("market_year", title="Market year"), alt.Tooltip("group", title="Consumer"),
                 alt.Tooltip("domestic_consumption_mt:Q", title="Consumption (t)", format=",.0f")],
    ).properties(title="Consumption by largest consumers", height=340),
        cons.pivot(index="market_year", columns="group", values="domestic_consumption_mt").reset_index())
    components.section("Definitions")
    st.markdown("- **Consumption:** USDA PSD domestic consumption (metric tons, in-shell), by market year.\n"
                "- **Imports and exports:** FAOSTAT in-shell trade, by calendar year.\n"
                "- **Re-exporters:** countries that export pistachios they do not grow: Hong Kong, the UAE, "
                "Germany, Belgium, the Netherlands, China and Vietnam (`serving.dim_country`).\n"
                "- **Consumer-trend events** come from `serving.market_events`, each with a cited source.")

components.limitations(summary)
