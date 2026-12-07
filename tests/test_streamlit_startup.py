"""Regression tests for app startup failures; no database is needed."""

import sys
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app" / "streamlit_app.py"
sys.path.insert(0, str(APP.parent))

import db  # noqa: E402  (the app imports this module by the same name)


class StartupFailureTest(unittest.TestCase):
    def test_database_failure_is_visible_in_main_page(self):
        failure = "fe_sendauth: no password supplied"
        with mock.patch.object(db, "missing_serving_tables", side_effect=RuntimeError(failure)):
            app = AppTest.from_file(str(APP)).run(timeout=15)

        self.assertFalse(app.exception)
        self.assertTrue(any(failure in error.value for error in app.main.error))
        self.assertTrue(any("scripts/setup_db.sh" in info.value for info in app.main.info))

    def test_missing_tables_are_visible_in_main_page(self):
        with mock.patch.object(db, "missing_serving_tables", return_value=["world_supply_year"]):
            app = AppTest.from_file(str(APP)).run(timeout=15)

        self.assertFalse(app.exception)
        self.assertTrue(any("world_supply_year" in error.value for error in app.main.error))


if __name__ == "__main__":
    unittest.main()
