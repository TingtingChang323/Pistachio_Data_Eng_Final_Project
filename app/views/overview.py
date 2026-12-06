"""Overview: the four answers at a glance, with the market's current state."""

from html import escape

import streamlit as st

import components
import theme
from src.analysis import loaders, q1_supply, q2_demand, q3_prices, q4_prediction
from src.analysis.summary import Kpi, signed_pct

components.hero("Pistachio Market Explorer", "What moves the world pistachio market?", "pistachio_banner",
                "Supply, trade and prices from USDA, FAOSTAT and the Administrative Committee for Pistachios, read "
                "live from our pipeline and lined up with the weather, policy and consumer events behind them.")

ws = loaders.world_supply()
wt = loaders.world_trade()
events = loaders.market_events()
q1 = q1_supply.summarize(ws, events, loaders.us_inventory())
q2 = q2_demand.summarize(ws, wt, loaders.importer_year(), events)
q3 = q3_prices.summarize(wt, loaders.exporter_year(), events)
q4 = q4_prediction.summarize(q4_prediction.prepare(loaders.price_model_features()))
us = q2_demand.summarize_us_shipments(loaders.us_shipments(), loaders.us_export_destinations())

last, prev = ws.iloc[-1], ws.iloc[-2]
trade = wt.iloc[-1]
components.section("The market now")
components.kpi_row([
    Kpi(f"{last.production_mt / 1000:,.0f}k t", f"World production, {last.market_year}",
        f"{signed_pct(last.production_yoy_pct)} vs the year before (USDA PSD)"),
    Kpi(f"{last.stocks_to_use_pct:.1f}%", f"Stocks-to-use, {last.market_year}",
        f"{last.stocks_to_use_pct - prev.stocks_to_use_pct:+.1f} points vs the year before"),
    Kpi(f"{trade.producer_export_mt / 1000:,.0f}k t", f"Producer exports, {int(trade.year)}",
        f"{signed_pct(trade.producer_export_mt_yoy_pct)} vs the year before (FAOSTAT)"),
    Kpi(f"{us.metrics['export_ytd'] / 1000:,.0f}k t", "US exports, crop year to date",
        f"Through {us.metrics['latest_month']} (ACP)"),
])

components.section("Four questions, four answers", "The headline number behind each answer. Open a page for "
                                                   "the evidence, the outside events and the limits.")
cards = [("Q1", "Supply", "Did weak harvests lead to tighter global supplies?", "supply", q1, "views/q1_supply.py"),
         ("Q2", "Demand & trade", "How have consumption and trade patterns changed?", "trade", q2,
          "views/q2_demand.py"),
         ("Q3", "Prices", "How do trade volumes relate to unit values and producer prices?", "prices", q3,
          "views/q3_prices.py"),
         ("Q4", "Prediction", "Can harvest, stocks and export demand predict next year's price?", "prediction", q4,
          "views/q4_prediction.py")]
for col, (number, topic, question, icon, summary, page) in zip(st.columns(4, gap="medium"), cards):
    kpi = summary.kpis[0]
    with col:
        st.html(f'<div class="pst-qcard"><img src="{theme.icon(icon)}" alt="">'
                f'<div class="pst-eyebrow">{number} · {escape(topic)}</div><p><strong>{escape(question)}</strong></p>'
                f'<div class="pst-kpi-value">{escape(kpi.value)}</div><p>{escape(kpi.label)}</p></div>')
        st.page_link(page, label="Read the answer →")

with st.expander("Data coverage"):
    st.dataframe(loaders.read_metadata("source_coverage"), hide_index=True, width="stretch")
