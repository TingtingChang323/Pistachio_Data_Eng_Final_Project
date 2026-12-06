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

from src.analysis.summary import Summary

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
    "Harvest and export change (default)": DEFAULT_FEATURES,
    "Default + stocks-to-use": [*DEFAULT_FEATURES, "Stocks-to-use (country)"],
    "World totals only": ["World harvest change", "World stocks-to-use", "World export demand change"],
}
BASELINES = {"Baseline (no change)": "assuming no change", "Drift only": "the average past change"}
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
        versus = "; ".join(f"{abs(1 - mae['Model'] / mae[m]) * 100:.0f}% {'below' if mae['Model'] < mae[m] else 'above'} "
                           f"{phrase} (${mae[m]:.2f})" for m, phrase in BASELINES.items())
        headline = (f"Across {len(preds)} out-of-sample predictions of {years} prices, the model's average "
                    f"error is ${mae['Model']:.2f}/kg: {versus}.")
    else:
        headline = (f"Without features, the average past change gives an error of ${mae['Drift only']:.2f}/kg "
                    f"against ${mae['Baseline (no change)']:.2f}/kg for assuming no change ({len(preds)} predictions).")
    s = Summary(headline=headline)

    by_set = pd.DataFrame(
        [{"Method": name, "MAE ($/kg)": _model_mae(df, feats, ridge, min_train)} for name, feats in FEATURE_SETS.items()]
        + [{"Method": m, "MAE ($/kg)": mae[m]} for m in BASELINES])
    s.tables["Backtest scores"] = scores.round(2)
    s.tables[FEATURE_SET_TABLE] = by_set.round(3)
    if not forecasts.empty:
        s.tables["Indicative forecasts for the next unpriced year"] = forecasts.reset_index(drop=True).round(2)
    best = by_set.sort_values("MAE ($/kg)").iloc[0]
    s.findings.append(f"On the same {len(preds)} predictions, the lowest error comes from {best.Method.lower()} "
                      f"(${best['MAE ($/kg)']:.2f}/kg); adding stocks-to-use or using world totals raises it.")
    if not coefs.empty:
        drift = np.exp(coefs.iloc[0]["Coefficient (per 1 SD)"]) - 1
        largest = coefs.iloc[1:]["Coefficient (per 1 SD)"].abs().max()
        drift_share = (mae["Baseline (no change)"] - mae["Drift only"]) / (mae["Baseline (no change)"] - mae["Model"])
        s.findings.append(f"The intercept implies grower prices fell {abs(drift) * 100:.1f}% a year on average. That "
                          f"drift alone accounts for {drift_share * 100:.0f}% of the gain over assuming no change; "
                          f"the feature coefficients are small (at most {largest:.3f} per SD of the log change).")
    miss = preds.assign(err=preds.get("Model", preds["Drift only"]) - preds.target_price_usd_per_kg)
    worst = miss.loc[miss.err.abs().idxmax()]
    s.findings.append(f"Largest miss: {worst.country} {int(worst.target_year)}, when the price moved "
                      f"{(worst.target_price_usd_per_kg / worst.producer_price_usd_per_kg - 1) * 100:+.0f}% "
                      f"(${worst.producer_price_usd_per_kg:.2f} to ${worst.target_price_usd_per_kg:.2f}/kg).")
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
