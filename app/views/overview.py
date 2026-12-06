import streamlit as st

from src.analysis import loaders, q1_supply, q2_demand, q3_prices, q4_prediction

st.title("Pistachio Market Explorer")
st.caption("Live from the pipeline's serving tables: USDA PSD, FAOSTAT trade and producer prices, "
           "and ACP monthly reports.")

ws = loaders.world_supply()
wt = loaders.world_trade()
im = loaders.importer_year()
ex = loaders.exporter_year()
events = loaders.market_events()
q1 = q1_supply.summarize(ws, events, loaders.us_inventory())
q2 = q2_demand.summarize(ws, wt, im, events)
q3 = q3_prices.summarize(wt, ex, events)
q4 = q4_prediction.summarize(q4_prediction.prepare(loaders.price_model_features()))
us = q2_demand.summarize_us_shipments(loaders.us_shipments(), loaders.us_export_destinations())

last, prev = ws.iloc[-1], ws.iloc[-2]
t1, t0 = wt.iloc[-1], wt.iloc[-2]
c = st.columns(4)
c[0].metric(f"World production {last.market_year}", f"{last.production_mt / 1000:,.0f}k t",
            f"{last.production_yoy_pct:+.1f}% vs prior year")
c[1].metric(f"Stocks-to-use {last.market_year}", f"{last.stocks_to_use_pct:.1f}%",
            f"{last.stocks_to_use_pct - prev.stocks_to_use_pct:+.1f} pts", delta_color="off")
c[2].metric(f"Producer exports {int(t1.year)}", f"{t1.producer_export_mt / 1000:,.0f}k t",
            f"{t1.producer_export_mt_yoy_pct:+.1f}%")
c[3].metric(f"US exports, crop year to {us.metrics['latest_month']}", f"{us.metrics['export_ytd']:,.0f} t")

st.subheader("Answers so far")
for label, summary, target in [
    ("Q1 · Supply", q1, "views/q1_supply.py"),
    ("Q2 · Demand & trade", q2, "views/q2_demand.py"),
    ("Q3 · Markets & prices", q3, "views/q3_prices.py"),
    ("Q4 · Price prediction", q4, "views/q4_prediction.py"),
]:
    with st.container(border=True):
        st.markdown(f"**{label}**: {summary.headline}")
        st.page_link(target, label="Explore →")

st.subheader("Data coverage")
st.dataframe(loaders.read_metadata("source_coverage"), hide_index=True, width="stretch")
