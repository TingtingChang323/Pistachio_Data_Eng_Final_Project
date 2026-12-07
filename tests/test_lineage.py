"""Tests for src/serving/lineage.py, which draws the Pipeline architecture page; no database needed.

    python -m unittest discover tests
"""

import unittest

from src.serving import lineage
from src.serving.build import TABLES


class SqlSourcesTest(unittest.TestCase):
    def test_skips_comments_itself_and_snapshots(self):
        sql = ("-- built like serving.importer_year\n"
               "CREATE TABLE serving.x AS SELECT * FROM serving.trade_flows t\n"
               "JOIN clean.fao_pistachio_trade c USING (year)  -- not serving.dim_country\n"
               "WHERE snapshot_id = (SELECT snapshot_id FROM raw.fao_trade_snapshots);\n"
               "SELECT 1 FROM serving.trade_flows;")
        self.assertEqual(lineage.sql_sources(sql, "serving.x"),
                         ["serving.trade_flows", "clean.fao_pistachio_trade"])


class ServingSourcesTest(unittest.TestCase):
    def test_every_gold_table_reads_only_tables_built_before_it(self):
        sources = lineage.serving_sources()
        built = set()
        for table in TABLES:
            for upstream in sources[f"serving.{table}"]:
                if upstream.startswith("serving."):
                    self.assertIn(upstream, built, f"serving.{table} reads {upstream} before it is built")
                elif upstream.startswith("clean."):
                    self.assertIn(upstream, lineage.CLEAN_SOURCES)
            built.add(f"serving.{table}")

    def test_every_gold_table_has_an_upstream(self):
        for table, upstream in lineage.serving_sources().items():
            self.assertTrue(upstream or table in lineage.FILE_SOURCES, table)


if __name__ == "__main__":
    unittest.main()
