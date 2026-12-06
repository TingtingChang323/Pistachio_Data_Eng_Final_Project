"""Q4: can harvest, ending stocks, and export demand predict next year's producer price?

The target is the log change in price, log(price t+1 / price t), so countries with different
price levels share one model. The historical-price baseline predicts no change (price t+1 =
price t). Models are ordinary least squares with a small ridge penalty on standardized
features, evaluated with an expanding window: to predict feature year T, fit only on rows
whose target year is <= T, so no model ever sees the year it predicts.
"""

import numpy as np
import pandas as pd

FEATURES = {
    "Harvest change (country)": "d_production",
    "Stocks-to-use (country)": "stocks_to_use_pct",
    "Export demand change (country)": "d_export",
    "World harvest change": "d_world_production",
    "World stocks-to-use": "world_stocks_to_use_pct",
    "World export demand change": "d_world_export",
}
DEFAULT_FEATURES = ["Harvest change (country)", "Stocks-to-use (country)", "Export demand change (country)"]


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
    usable = df.dropna(subset=cols + ["producer_price_usd_per_kg"])
    train_all = usable.dropna(subset=["y"])
    preds = []
    for year in sorted(train_all.feature_year.unique()):
        train = train_all[train_all.target_year <= year]
        test = train_all[train_all.feature_year == year]
        if len(train) < min_train or test.empty:
            continue
        out = test[["country", "feature_year", "target_year", "producer_price_usd_per_kg",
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
