"""Tests for the analysis rules behind the Q1-Q4 answers. Run from the repository root:

    python -m unittest discover tests

They use small made-up frames, not the database.
"""

import math
import unittest

import numpy as np
import pandas as pd

from src.analysis import q1_supply, q2_demand, q3_prices, q4_prediction
from src.analysis.summary import change_words, pct_change_at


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


class WeatherShockTest(unittest.TestCase):
    def test_offset_measures_how_much_of_the_loss_other_producers_made_up(self):
        # Iran loses 100k t in 2018 while the US adds 150k t: other producers more than made up the
        # loss (150%), which is why world production can rise in a shock year.
        ws = pd.DataFrame({"market_year_start": [2017, 2018], "market_year": ["2017/2018", "2018/2019"],
                           "us_production_mt": [300e3, 450e3], "iran_production_mt": [200e3, 100e3],
                           "turkiye_production_mt": [100e3, 100e3]})
        ws["production_mt"] = ws.us_production_mt + ws.iran_production_mt + ws.turkiye_production_mt
        ws["available_supply_mt"] = ws.production_mt * 1.2
        ws["stocks_to_use_pct"] = [20.0, 22.0]
        shocks = pd.DataFrame({"year": [2018], "m49": ["364"], "name": ["Iran"], "category": ["weather"],
                               "event": ["Spring frost"], "source_name": ["News"],
                               "source_url": ["https://example.org/frost"]})

        row = q1_supply.shock_table(ws, shocks).iloc[0]

        self.assertAlmostEqual(row["Own crop (%)"], -50.0)
        self.assertAlmostEqual(row[q1_supply.OFFSET], 150.0)
        self.assertAlmostEqual(row["World production (%)"], 8.3)

    def test_receipts_compare_the_same_month_a_year_earlier(self):
        # Receipts build up through the season, so October must be compared with last October,
        # not with September of the same season.
        inventory = pd.DataFrame({"inventory_item": "crop_receipts",
                                  "report_month": ["2025-10", "2026-09", "2026-10"],
                                  "quantity_mt": [700.0, 290.0, 310.0]})

        receipts = q1_supply.receipts_to_date(inventory)

        self.assertEqual(receipts["month"], "2026-10")
        self.assertEqual(receipts["before_mt"], 700.0)


class ImporterShiftTest(unittest.TestCase):
    def test_one_unusual_year_does_not_set_the_trend(self):
        # Hong Kong's imports collapse but spike in the final year. Comparing endpoints would call
        # that growth; the window averages must still show the decline.
        im = pd.DataFrame({"name": "Hong Kong", "year": [2015, 2016, 2017, 2022, 2023, 2024],
                           "import_mt": [100.0, 100.0, 100.0, 10.0, 10.0, 200.0]})

        shift = q2_demand.importer_shift(im, before=range(2015, 2018), after=range(2022, 2025))

        self.assertGreater(im.import_mt.iloc[-1], im.import_mt.iloc[0])
        self.assertLess(shift.loc["Hong Kong", "change"], 0)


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


class InsightTest(unittest.TestCase):
    """Insights are read as text, next to the KPI cards, so they must add to the cards and read as sentences."""

    def setUp(self):
        self.summary = q4_prediction.summarize(q4_prediction.prepare(price_features()))

    def test_insights_do_not_repeat_the_kpi_numbers(self):
        kpi_values = {kpi.value for kpi in self.summary.kpis}
        self.assertTrue(self.summary.insights)
        for insight in self.summary.insights:
            self.assertNotIn(insight.value, kpi_values, insight.title)

    def test_insights_are_complete_sentences(self):
        for insight in self.summary.insights:
            self.assertTrue(insight.text[0].isupper() or insight.text[0].isdigit(), insight.text)
            self.assertTrue(insight.text.endswith((".", "\u201d")), insight.text)

    def test_a_change_that_rounds_to_zero_reads_as_flat(self):
        self.assertEqual(change_words(0.3), "was flat")
        self.assertEqual(change_words(-4.4), "fell 4%")
        self.assertEqual(change_words(12.0), "rose 12%")
