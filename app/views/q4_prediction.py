import altair as alt
import streamlit as st

import charts
from src.analysis import loaders
from src.analysis import q4_prediction as model

st.title("Q4 · Can harvest, stocks, and export demand predict next year's producer price?")
st.caption("One row per producer (United States, Iran, Türkiye) and feature year t, from "
           "`serving.price_model_features`. Target: FAOSTAT producer price in t + 1. Baseline: the price "
           "stays where it was in t.")

df = model.prepare(loaders.price_model_features())

with st.sidebar:
    st.subheader("Model settings")
    labels = st.multiselect("Features (year t)", list(model.FEATURES), default=model.DEFAULT_FEATURES)
    ridge = st.slider("Ridge penalty", 0.0, 10.0, 1.0, 0.5,
                      help="Shrinks coefficients toward zero; helps with so few rows.")
    min_train = st.slider("Minimum training rows before the first test year", 6, 24, 12)

st.warning("Ending stocks for market year t close partway into year t + 1, so they are not fully known "
           "when the price is set. The stocks-to-use features carry that overlap; leave them out for a "
           "strictly forward-looking test.", icon="⚠️")

preds, scores, coefs, forecasts = model.evaluate(df, labels, ridge, min_train)
if preds.empty:
    st.error("Not enough rows to backtest with these settings. Lower the minimum training rows.")
    st.stop()

st.subheader("Backtest (expanding window)")
st.caption(f"{len(preds)} out-of-sample predictions, test years {int(preds.feature_year.min())}-"
           f"{int(preds.feature_year.max())} (predicting {int(preds.target_year.min())}-"
           f"{int(preds.target_year.max())} prices). Each prediction uses a model fit only on earlier years.")
best = scores.sort_values("MAE ($/kg)").iloc[0]
cols = st.columns(len(scores))
for c, (_, row) in zip(cols, scores.iterrows()):
    c.metric(row.Method, f"${row['MAE ($/kg)']:.2f}/kg MAE",
             None if row.Method.startswith("Baseline") else f"{row['Skill vs baseline (%)']:+.0f}% vs baseline")
mae = scores.set_index("Method")["MAE ($/kg)"]
if "Model" in mae:
    verdict = "beats" if mae["Model"] < mae["Baseline (no change)"] else "does not beat"
    st.info(f"With these features the model **{verdict}** the historical-price baseline on mean absolute "
            f"error (${mae['Model']:.2f} vs ${mae['Baseline (no change)']:.2f}/kg). "
            f"Lowest error overall: {best.Method}.")
else:
    st.info("No features selected: comparing drift-only against the baseline.")
st.dataframe(scores.style.format({"MAE ($/kg)": "{:.2f}", "RMSE ($/kg)": "{:.2f}", "MAPE (%)": "{:.1f}",
                                  "Skill vs baseline (%)": "{:+.1f}"}), hide_index=True, width="stretch")

methods = [m for m in ["Baseline (no change)", "Drift only", "Model"] if m in preds]
long = preds.melt(id_vars=["country", "target_year"], value_vars=["target_price_usd_per_kg", *methods],
                  var_name="series", value_name="usd")
long["series"] = long.series.replace({"target_price_usd_per_kg": "Actual"})
order = ["Actual", *methods]
scale = charts.color_scale(order, {"Actual": "#191919", "Baseline (no change)": charts.GRAY,
                                   "Drift only": charts.ORANGE, "Model": charts.BLUE})
chart = alt.Chart(long).mark_line(point=alt.OverlayMarkDef(size=50, filled=True), strokeWidth=2).encode(
    x=alt.X("target_year:O", title="Predicted year"),
    y=alt.Y("usd:Q", title="US$ per kg", scale=alt.Scale(zero=False)),
    color=alt.Color("series:N", title="", scale=scale, sort=order, legend=alt.Legend(orient="top")),
    strokeDash=alt.condition(alt.datum.series == "Actual", alt.value([1, 0]), alt.value([4, 3])),
    tooltip=[alt.Tooltip("country", title="Country"), alt.Tooltip("target_year", title="Year"),
             alt.Tooltip("series", title="Series"), alt.Tooltip("usd:Q", title="US$/kg", format="$.2f")],
).properties(width=230, height=240).facet(column=alt.Column("country:N", title=None)).resolve_scale(y="independent")
st.altair_chart(chart, theme="streamlit")
with st.expander("Table view"):
    st.dataframe(preds, hide_index=True, width="stretch")

left, right = st.columns(2)
with left:
    st.subheader("Coefficients (fit on all training rows)")
    if coefs.empty:
        st.write("No features selected: the model is drift only.")
    else:
        st.dataframe(coefs.style.format({"Coefficient (per 1 SD)": "{:+.3f}"}), hide_index=True,
                     width="stretch")
        st.caption("Effect on the log price change of a one-standard-deviation move in each feature. "
                   "Negative harvest or stocks coefficients mean bigger supply → lower next-year price.")
with right:
    st.subheader("Forecast for the next unpriced year")
    if forecasts.empty:
        st.write("No rows have every feature and a current price but no target yet.")
    else:
        st.dataframe(forecasts.rename(columns={"producer_price_usd_per_kg": "Price in t ($/kg)",
                                               "feature_year": "t", "target_year": "t + 1"})
                     .style.format({"Price in t ($/kg)": "{:.2f}", "Forecast price ($/kg)": "{:.2f}",
                                    "Forecast change (%)": "{:+.1f}"}), hide_index=True, width="stretch")
        st.caption("Indicative only: trained on very few rows.")

with st.expander("Feature table"):
    st.dataframe(df, hide_index=True, width="stretch")
