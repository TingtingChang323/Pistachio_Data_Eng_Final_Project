import streamlit as st

import analysis
import db

st.title("Pistachio Market Explorer")
st.caption("Live from the pipeline's serving tables: USDA PSD, FAOSTAT trade and producer prices, "
           "and ACP monthly reports.")

ws = analysis.world_supply()
wt = analysis.world_trade()
im = analysis.importer_year()
ex = analysis.exporter_year()
q1 = analysis.q1_supply(ws)
q2 = analysis.q2_demand(ws, wt, im)
q3 = analysis.q3_prices(wt, ex)
us = analysis.us_shipments_summary()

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
    ("Q1 · Supply", q1, "views/supply.py"),
    ("Q2 · Demand & trade", q2, "views/demand.py"),
    ("Q3 · Markets & prices", q3, "views/prices.py"),
]:
    with st.container(border=True):
        st.markdown(f"**{label}**: {summary.headline}")
        st.page_link(target, label="Explore →")
with st.container(border=True):
    st.markdown("**Q4 · Price prediction**: compare simple models against the historical-price "
                "baseline with a live backtest, and pick the features yourself.")
    st.page_link("views/prediction.py", label="Explore →")

st.subheader("Data coverage")
coverage = db.sql_frame("""
    SELECT 'USDA PSD' AS source, min(market_year) || ' to ' || max(market_year) AS coverage,
           count(*) AS rows FROM serving.supply_balance
    UNION ALL SELECT 'FAOSTAT trade', min(year) || ' to ' || max(year), count(*) FROM serving.trade_flows
    UNION ALL SELECT 'FAOSTAT producer prices', min(year) || ' to ' || max(year), count(*)
           FROM serving.exporter_year WHERE producer_price_usd_per_kg IS NOT NULL
    UNION ALL SELECT 'ACP monthly reports', min(report_month) || ' to ' || max(report_month), count(*)
           FROM serving.us_shipments_monthly
""")
st.dataframe(coverage, hide_index=True, width="stretch")
