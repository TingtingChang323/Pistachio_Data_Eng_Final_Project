"""Q4 · Prediction: does a small model beat simple rules for next year's grower price?"""

import altair as alt
import pandas as pd
import streamlit as st

import charts
import components
from src.analysis import figures, loaders, palette
from src.analysis import q4_prediction as model

SERIES_COLORS = {"Actual": palette.INK, "Baseline (no change)": palette.CONTEXT_GRAY,
                 "Drift only": palette.MEASURE_COLORS[1], "Model": palette.PISTACHIO_DARK}
SCORE_FORMAT = {"MAE ($/kg)": "{:.2f}", "RMSE ($/kg)": "{:.2f}", "MAPE (%)": "{:.1f}",
                "Skill vs baseline (%)": "{:+.1f}"}


def prediction_chart(preds: pd.DataFrame) -> alt.FacetChart:
    """Actual vs predicted price per producer; one panel each, since price levels differ."""
    methods = [m for m in SERIES_COLORS if m in preds]
    long = preds.melt(id_vars=["country", "target_year"], value_vars=["target_price_usd_per_kg", *methods],
                      var_name="series", value_name="usd")
    long["series"] = long.series.replace({"target_price_usd_per_kg": "Actual"})
    order = ["Actual", *methods]
    return alt.Chart(long).mark_line(point=alt.OverlayMarkDef(size=50, filled=True), strokeWidth=2).encode(
        x=alt.X("target_year:O", title="Predicted year", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("usd:Q", title="US$ per kg", scale=alt.Scale(zero=False), axis=alt.Axis(format="$.2~f")),
        color=alt.Color("series:N", title=None, sort=order,
                        scale=alt.Scale(domain=order, range=[SERIES_COLORS[s] for s in order])),
        strokeDash=alt.condition(alt.datum.series == "Actual", alt.value([1, 0]), alt.value([4, 3])),
        tooltip=[alt.Tooltip("country", title="Country"), alt.Tooltip("target_year", title="Year"),
                 alt.Tooltip("series", title="Series"), alt.Tooltip("usd:Q", title="US$/kg", format="$.2f")],
    ).properties(width=250, height=240).facet(
        column=alt.Column("country:N", title=None, header=alt.Header(labelFontSize=13, labelColor=palette.INK))
    ).resolve_scale(y="independent").properties(title=alt.Title(
        "Actual vs predicted grower price", subtitle="Each prediction uses a model fit only on earlier years"))


df = model.prepare(loaders.price_model_features())
summary = model.summarize(df)

components.page_header("Q4", "Prediction",
                       "Can harvest, stocks, and export demand predict next year's producer price?",
                       "prediction_banner")
components.answer_card(summary.headline)
components.kpi_row(summary.kpis)
charts.show(figures.error_by_method(summary.tables[model.FEATURE_SET_TABLE]))
components.section("Key insights")
components.key_insights(summary.insights, summary.implication)

evidence, try_tab, method = st.tabs(["Evidence", "Try your own features", "Data & method"])

with evidence:
    preds, scores, coefs, forecasts = model.evaluate(df, model.DEFAULT_FEATURES)
    components.section("Which inputs help",
                       "Every feature set is scored on the same out-of-sample predictions; lower error is better.")
    components.emphasized_table(summary, model.FEATURE_SET_TABLE)
    components.section("Backtest of the default model", f"{len(preds)} out-of-sample predictions, expanding window.")
    st.dataframe(scores.style.format(SCORE_FORMAT), hide_index=True, width="stretch")
    charts.show(prediction_chart(preds), preds)

with try_tab:
    controls, results = st.columns([1, 2], gap="large")
    with controls:
        labels = st.multiselect("Features (known in year t)", list(model.FEATURES), default=model.DEFAULT_FEATURES)
        ridge = st.slider("Ridge penalty", 0.0, 10.0, 1.0, 0.5,
                          help="Shrinks coefficients toward zero; helps with so few rows.")
        min_train = st.slider("Minimum training rows before the first test year", 6, 24, 12)
        late = [label for label in labels if label in model.LATE_FEATURES]
        if late:
            st.warning(f"{', '.join(late)}: ending stocks for market year t close partway into year t + 1, so "
                       "they are not fully known when the price is set.")
    own_preds, own_scores, _, _ = model.evaluate(df, labels, ridge, min_train)
    with results:
        if own_preds.empty:
            st.error("Not enough rows to backtest with these settings. Lower the minimum training rows.")
        else:
            st.caption(f"{len(own_preds)} predictions of {int(own_preds.target_year.min())}-"
                       f"{int(own_preds.target_year.max())} prices.")
            for col, (_, row) in zip(st.columns(len(own_scores)), own_scores.iterrows()):
                skill = row["Skill vs baseline (%)"]
                col.metric(row.Method, f"${row['MAE ($/kg)']:.2f}/kg",
                           None if row.Method.startswith("Baseline") else f"{-skill:+.0f}% error vs baseline",
                           delta_color="inverse", border=True)
    if not own_preds.empty:
        charts.show(prediction_chart(own_preds), own_preds)

with method:
    components.units_note()
    left, right = st.columns(2, gap="large")
    with left:
        components.section("Coefficients", "Default model, fit on all training rows. Effect on the log price "
                                           "change of a one-standard-deviation move in each feature.")
        st.dataframe(coefs.style.format({"Coefficient (per 1 SD)": "{:+.3f}"}), hide_index=True, width="stretch")
    with right:
        components.section("Forecast for the next unpriced year", "Indicative only: trained on very few rows.")
        st.dataframe(forecasts.rename(columns={"producer_price_usd_per_kg": "Price in t ($/kg)",
                                               "feature_year": "t", "target_year": "t + 1"})
                     .style.format({"Price in t ($/kg)": "{:.2f}", "Forecast price ($/kg)": "{:.2f}",
                                    "Forecast change (%)": "{:+.1f}"}), hide_index=True, width="stretch")
    components.section("Definitions")
    st.markdown("- **Rows:** one per producer (United States, Iran, Türkiye) and feature year t, from "
                "`serving.price_model_features`.\n"
                "- **Target:** FAOSTAT grower price in t + 1.\n"
                "- **Baselines:** the price stays where it was in t (no change), or moves by the average past "
                "change (drift).\n"
                "- **Model:** ridge regression on the log price change, refit each test year on earlier years only.")
    with st.expander("Feature table"):
        st.dataframe(df, hide_index=True, width="stretch")

components.limitations(summary)
