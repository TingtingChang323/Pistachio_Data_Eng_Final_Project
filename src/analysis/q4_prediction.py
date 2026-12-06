"""Q4: can harvest, ending stocks, and export demand predict next year's producer price?

The target is the log change in price, log(price t+1 / price t), so countries with different
price levels share one model. The historical-price baseline predicts no change (price t+1 =
price t). Models are ordinary least squares with a small ridge penalty on standardized
features, evaluated with an expanding window: to predict feature year T, fit only on rows
whose target year is <= T, so no model ever sees the year it predicts. Every feature set is
scored on the same rows (those with every feature), so their errors can be compared.
"""

import numpy as np
import pandas as pd

from src.analysis.summary import Insight, Kpi, Summary, change_words, possessive, signed_pct

FEATURES = {
    "Harvest change (country)": "d_production",
    "Stocks-to-use (country)": "stocks_to_use_pct",
    "Export demand change (country)": "d_export",
    "World harvest change": "d_world_production",
    "World stocks-to-use": "world_stocks_to_use_pct",
    "World export demand change": "d_world_export",
}
# Known at harvest time. Ending stocks close partway into the target year, so the stocks-to-use
# features (LATE_FEATURES) are not fully known when the price is set.
DEFAULT_FEATURES = ["Harvest change (country)", "Export demand change (country)"]
LATE_FEATURES = ["Stocks-to-use (country)", "World stocks-to-use"]
FEATURE_SETS = {
    "Harvest + export change": DEFAULT_FEATURES,
    "Harvest + export + stocks-to-use": [*DEFAULT_FEATURES, "Stocks-to-use (country)"],
    "World totals only": ["World harvest change", "World stocks-to-use", "World export demand change"],
}
BASELINES = {"Baseline (no change)": "assuming no change", "Drift only": "extending the average trend"}
FEATURE_SET_TABLE = "Error by feature set (same predictions)"


def prepare(features: pd.DataFrame) -> pd.DataFrame:
    """Add year-on-year log changes and the log-change target."""
    df = features.sort_values(["m49", "feature_year"]).copy()
    by = df.groupby("m49")
    df["d_production"] = np.log(df.production_mt) - np.log(by.production_mt.shift())
    df["d_export"] = np.log(df.export_mt) - np.log(by.export_mt.shift())
    df["d_world_production"] = np.log(df.world_production_mt) - np.log(by.world_production_mt.shift())
    df["d_world_export"] = np.log(df.world_producer_export_mt) - np.log(by.world_producer_export_mt.shift())
    df["y"] = np.log(df.target_price_usd_per_kg / df.producer_price_usd_per_kg)
    df["country"] = df.country_name.replace({"United States of America": "United States",
                                             "Iran (Islamic Republic of)": "Iran"})
    return df


def _fit(train: pd.DataFrame, cols: list[str], ridge: float):
    x = train[cols].to_numpy(float)
    mu, sd = x.mean(0), x.std(0)
    sd[sd == 0] = 1
    z = (x - mu) / sd
    a = np.column_stack([np.ones(len(z)), z])
    penalty = ridge * np.eye(a.shape[1])
    penalty[0, 0] = 0
    beta = np.linalg.solve(a.T @ a + penalty, a.T @ train.y.to_numpy(float))
    return beta, mu, sd


def _predict(rows: pd.DataFrame, cols: list[str], beta, mu, sd) -> np.ndarray:
    z = (rows[cols].to_numpy(float) - mu) / sd
    return beta[0] + z @ beta[1:]


def evaluate(df: pd.DataFrame, labels: list[str], ridge: float = 1.0, min_train: int = 12):
    """Expanding-window backtest. Returns (predictions, scores, coefficients, forecasts)."""
    cols = [FEATURES[label] for label in labels]
    usable = df.dropna(subset=[*FEATURES.values(), "producer_price_usd_per_kg"])
    train_all = usable.dropna(subset=["y"])
    preds = []
    for year in sorted(train_all.feature_year.unique()):
        train = train_all[train_all.target_year <= year]
        test = train_all[train_all.feature_year == year]
        if len(train) < min_train or test.empty:
            continue
        out = test[["m49", "country", "feature_year", "target_year", "producer_price_usd_per_kg",
                    "target_price_usd_per_kg"]].copy()
        drift = train.y.mean()
        out["Baseline (no change)"] = out.producer_price_usd_per_kg
        out["Drift only"] = out.producer_price_usd_per_kg * np.exp(drift)
        if cols:
            beta, mu, sd = _fit(train, cols, ridge)
            out["Model"] = out.producer_price_usd_per_kg * np.exp(_predict(test, cols, beta, mu, sd))
        preds.append(out)
    preds = pd.concat(preds) if preds else pd.DataFrame()

    scores = []
    for name in ["Baseline (no change)", "Drift only", "Model"]:
        if name not in preds:
            continue
        err = preds[name] - preds.target_price_usd_per_kg
        scores.append({"Method": name, "MAE ($/kg)": err.abs().mean(),
                       "RMSE ($/kg)": np.sqrt((err ** 2).mean()),
                       "MAPE (%)": (err.abs() / preds.target_price_usd_per_kg).mean() * 100,
                       "Predictions": len(err)})
    scores = pd.DataFrame(scores)
    if not scores.empty:
        base = scores.loc[scores.Method == "Baseline (no change)", "MAE ($/kg)"].iloc[0]
        scores["Skill vs baseline (%)"] = (1 - scores["MAE ($/kg)"] / base) * 100

    coefs, forecasts = pd.DataFrame(), pd.DataFrame()
    if cols and len(train_all) >= min_train:
        beta, mu, sd = _fit(train_all, cols, ridge)
        coefs = pd.DataFrame({"Feature": ["Intercept (average log change)", *labels],
                              "Coefficient (per 1 SD)": beta})
        latest = usable[usable.y.isna()]
        if not latest.empty:
            forecasts = latest[["country", "feature_year", "target_year", "producer_price_usd_per_kg"]].copy()
            forecasts["Forecast price ($/kg)"] = (latest.producer_price_usd_per_kg
                                                  * np.exp(_predict(latest, cols, beta, mu, sd)))
            forecasts["Forecast change (%)"] = (forecasts["Forecast price ($/kg)"]
                                                / forecasts.producer_price_usd_per_kg - 1) * 100
    return preds, scores, coefs, forecasts


def _model_mae(df: pd.DataFrame, labels: list[str], ridge: float, min_train: int) -> float:
    scores = evaluate(df, labels, ridge, min_train)[1]
    return scores.set_index("Method").loc["Model", "MAE ($/kg)"]


def summarize(df: pd.DataFrame, labels: list[str] = DEFAULT_FEATURES, ridge: float = 1.0,
              min_train: int = 12) -> Summary:
    """Backtest the chosen features against both baselines and compare the standard feature sets."""
    preds, scores, coefs, forecasts = evaluate(df, labels, ridge, min_train)
    if preds.empty:
        return Summary(headline="Not enough rows to backtest with these settings.")
    mae = scores.set_index("Method")["MAE ($/kg)"]
    years = f"{int(preds.target_year.min())}-{int(preds.target_year.max())}"
    if "Model" in mae:
        inputs = ("only what is known at harvest (the change in a country's crop and exports)"
                  if list(labels) == DEFAULT_FEATURES else ", ".join(labels).lower())
        versus = " and ".join(f"${mae[m]:.2f} when {phrase}" for m, phrase in BASELINES.items())
        headline = (f"Using {inputs}, the model misses next year's grower price by ${mae['Model']:.2f}/kg on "
                    f"average, against {versus} ({len(preds)} out-of-sample predictions of {years} prices).")
    else:
        headline = (f"Without features, the average past change gives an error of ${mae['Drift only']:.2f}/kg "
                    f"against ${mae['Baseline (no change)']:.2f}/kg for assuming no change ({len(preds)} predictions).")
    s = Summary(headline=headline)
    if "Model" in mae:
        skill = (1 - mae["Model"] / mae["Baseline (no change)"]) * 100
        s.kpis = [Kpi(f"${mae['Model']:.2f}", "Model error per kg", f"Mean absolute error, {len(preds)} predictions",
                      "answer"),
                  Kpi(f"${mae['Baseline (no change)']:.2f}", "Error when assuming no change", "Naive baseline"),
                  Kpi(f"${mae['Drift only']:.2f}", "Error when extending the average trend", "Drift baseline"),
                  Kpi(f"{-skill:+.0f}%", "Model error vs assuming no change", f"Prices for {years}",
                      "answer" if skill > 0 else "context")]
        s.implication = (f"Harvest-time data narrows next year's price error by {skill:.0f}% against a naive guess, "
                         f"on a small sample. Use the forecast for direction and a range in contract talks, not as a "
                         f"point price." if skill > 0 else
                         "These features do not beat a naive guess; plan with the current price and its usual range.")

    by_set = pd.DataFrame(
        [{"Method": name, "MAE ($/kg)": _model_mae(df, feats, ridge, min_train)} for name, feats in FEATURE_SETS.items()]
        + [{"Method": m, "MAE ($/kg)": mae[m]} for m in BASELINES])
    s.tables["Backtest scores"] = scores.round(2)
    s.tables[FEATURE_SET_TABLE] = by_set.round(3)
    s.emphasize(FEATURE_SET_TABLE, int(by_set["MAE ($/kg)"].idxmin()), "MAE ($/kg)")
    s.emphasize(FEATURE_SET_TABLE, int(by_set["MAE ($/kg)"].idxmin()), "Method")
    if not forecasts.empty:
        s.tables["Indicative forecasts for the next unpriced year"] = forecasts.reset_index(drop=True).round(2)
    ranked = by_set[by_set.Method.isin(FEATURE_SETS)].sort_values("MAE ($/kg)")
    best, rest = ranked.iloc[0], ranked.iloc[1:]
    others = " and ".join(f"${mae:.2f} with {method.lower()}" for method, mae in zip(rest.Method, rest["MAE ($/kg)"]))
    s.insights.append(Insight(
        f"{best.Method} predicts best",
        f"On the same {len(preds)} predictions, the model using {best.Method.lower()} misses by "
        f"${best['MAE ($/kg)']:.2f}/kg on average. Other inputs do worse: {others}.",
        f"${rest.iloc[0]['MAE ($/kg)']:.2f}", f"Error per kg with {rest.iloc[0].Method.lower()}",
        "FAOSTAT, USDA PSD"))
    if not coefs.empty and "Model" in mae:
        drift = np.exp(coefs.iloc[0]["Coefficient (per 1 SD)"]) - 1
        drift_share = (mae["Baseline (no change)"] - mae["Drift only"]) / (mae["Baseline (no change)"] - mae["Model"])
        s.insights.append(Insight(
            f"{'Most' if drift_share > 0.5 else 'Part'} of the gain comes from the price trend",
            f"Grower prices {'fell' if drift < 0 else 'rose'} {abs(drift) * 100:.1f}% a year on average in the "
            f"training years. Extending that trend alone delivers {drift_share * 100:.0f}% of the model's improvement "
            f"over assuming no change.",
            f"{drift_share * 100:.0f}%", "of the gain from the trend alone", "FAOSTAT"))
    predicted = preds.get("Model", preds["Drift only"])
    worst = preds.loc[(predicted - preds.target_price_usd_per_kg).abs().idxmax()]
    move = (worst.target_price_usd_per_kg / worst.producer_price_usd_per_kg - 1) * 100
    s.insights.append(Insight(
        f"The biggest miss: {worst.country} {int(worst.target_year)}",
        f"{possessive(worst.country)} grower price {change_words(move)} in {int(worst.target_year)}, from "
        f"${worst.producer_price_usd_per_kg:.2f} to ${worst.target_price_usd_per_kg:.2f}/kg. The "
        f"{'model' if 'Model' in preds else 'trend'} predicted ${predicted[worst.name]:.2f}.",
        signed_pct(move), f"{worst.country} grower price, {int(worst.target_year)}", "FAOSTAT"))
    s.limitations += [
        f"Only {int(df.y.notna().sum())} training rows from {df.m49.nunique()} countries and {len(preds)} test "
        f"predictions, all in {years}: the methods differ by at most ${mae.max() - mae.min():.2f}/kg, "
        f"which is not statistically robust.",
        "Iran's grower price is converted to US dollars, so exchange-rate swings move it as much as supply does.",
        "Stocks-to-use is known only partway into the target year, so the default model leaves it out.",
        "FAOSTAT producer prices end in 2024, so the 2025 and 2026 weather shocks fall outside the backtest.",
    ]
    s.metrics.update({m: mae[m] for m in mae.index})
    return s
