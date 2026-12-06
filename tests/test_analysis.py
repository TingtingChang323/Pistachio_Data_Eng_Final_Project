"""Tests for the analysis rules behind the Q1-Q4 answers. Run from the repository root:

    python -m unittest discover tests

They use small made-up frames, not the database.
"""

import math
import unittest

import numpy as np
import pandas as pd

from src.analysis import q3_prices, q4_prediction
from src.analysis.summary import pct_change_at


def price_features(seed: int = 0) -> pd.DataFrame:
    """A made-up serving.price_model_features: 3 countries x 12 years."""
    rng = np.random.default_rng(seed)
    rows = []
    for m49, name in [("840", "United States of America"), ("364", "Iran (Islamic Republic of)"),
                      ("792", "Türkiye")]:
        price = 6.0
        for year in range(2010, 2022):
            next_price = price * float(np.exp(rng.normal(-0.03, 0.15)))
            rows.append({"m49": m49, "country_name": name, "feature_year": year, "target_year": year + 1,
                         "production_mt": rng.uniform(1e5, 5e5), "export_mt": rng.uniform(5e4, 3e5),
                         "stocks_to_use_pct": rng.uniform(5, 40), "world_production_mt": rng.uniform(6e5, 1e6),
                         "world_producer_export_mt": rng.uniform(3e5, 5e5),
                         "world_stocks_to_use_pct": rng.uniform(10, 30),
                         "producer_price_usd_per_kg": price, "target_price_usd_per_kg": next_price})
            price = next_price
    return pd.DataFrame(rows)


class PriceModelTest(unittest.TestCase):
    def test_every_feature_set_is_scored_on_the_same_predictions(self):
        # A row missing only a world feature must drop out of every feature set, not just the sets
        # that use it; otherwise errors for different feature sets cover different years.
        features = price_features()
        features.loc[20, "world_stocks_to_use_pct"] = np.nan
        df = q4_prediction.prepare(features)

        scored = [q4_prediction.evaluate(df, labels)[1].set_index("Method")
                  for labels in q4_prediction.FEATURE_SETS.values()]

        self.assertEqual({s.loc["Model", "Predictions"] for s in scored}, {scored[0].loc["Model", "Predictions"]})
        self.assertEqual({round(s.loc["Baseline (no change)", "MAE ($/kg)"], 9) for s in scored},
                         {round(scored[0].loc["Baseline (no change)", "MAE ($/kg)"], 9)})

    def test_default_features_are_known_at_harvest_time(self):
        # Stocks-to-use closes partway into the target year; the default model must not use it.
        self.assertFalse(set(q4_prediction.DEFAULT_FEATURES) & set(q4_prediction.LATE_FEATURES))


class PriceLinkTest(unittest.TestCase):
    def test_prices_that_only_share_a_trend_do_not_look_linked(self):
        # Both prices rise 5% a year, but their yearly wiggles go in opposite directions. Levels
        # correlate almost perfectly; the Q3 answer must rest on the changes, which do not.
        years = np.arange(2000, 2020)
        wiggle = np.where(years % 2 == 0, 0.04, -0.04)
        frame = pd.DataFrame({"year": years, "export": 5 * np.exp(0.05 * (years - 2000) + wiggle),
                              "grower": 3 * np.exp(0.05 * (years - 2000) - wiggle)})

        r_levels = frame.export.corr(frame.grower)
        r_changes, n = q3_prices.change_correlation(frame, "export", "grower")

        self.assertGreater(r_levels, 0.9)
        self.assertLess(r_changes, 0)
        self.assertEqual(n, len(years) - 1)


class ChangeAtYearTest(unittest.TestCase):
    def test_change_needs_both_years(self):
        series = pd.Series({2017: 100.0, 2018: 23.0, 2020: 50.0})
        self.assertAlmostEqual(pct_change_at(series, 2018), -77.0)
        self.assertTrue(math.isnan(pct_change_at(series, 2020)))  # 2019 missing: no change to report


if __name__ == "__main__":
    unittest.main()
