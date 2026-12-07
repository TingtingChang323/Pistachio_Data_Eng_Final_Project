"""Tests for the connection settings in src/common/database.py; no database needed.

    python -m unittest discover tests
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.common import database


class EnvFileTest(unittest.TestCase):
    def write(self, text: str) -> Path:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / ".env"
        path.write_text(text, encoding="utf-8")
        return path

    def test_parses_values_comments_quotes_and_home(self):
        path = self.write("# comment\n\nPGHOST=db.example.com\nexport PGPORT=5433\n"
                          "PGUSER='team'\nPGSSLROOTCERT=~/cert.pem\nPGPASSWORD=a#b  # trailing\n")
        self.assertEqual(database.read_env_file(path), {
            "PGHOST": "db.example.com", "PGPORT": "5433", "PGUSER": "team",
            "PGSSLROOTCERT": os.path.expanduser("~/cert.pem"), "PGPASSWORD": "a#b"})

    def test_missing_file_is_empty(self):
        self.assertEqual(database.read_env_file(Path("/nonexistent/.env")), {})

    def test_shell_overrides_env_file_and_database_defaults(self):
        with mock.patch.object(database, "read_env_file", return_value={"PGHOST": "file", "PGUSER": "team"}), \
             mock.patch.dict(os.environ, {"PGHOST": "shell"}, clear=True):
            env = database.environment()
        self.assertEqual((env["PGHOST"], env["PGUSER"], env["PGDATABASE"]), ("shell", "team", "pistachio"))

    def test_password_error_without_host_points_to_env_file(self):
        with mock.patch.object(database, "read_env_file", return_value={}), \
             mock.patch.dict(os.environ, {}, clear=True):
            message = database._explain("fe_sendauth: no password supplied")
        self.assertIn("No PGHOST is set", message)
        self.assertIn(".env.example", message)

    def test_password_error_with_host_shows_pgpass_line(self):
        settings = {"PGHOST": "db.example.com", "PGUSER": "team"}
        with mock.patch.object(database, "read_env_file", return_value=settings), \
             mock.patch.dict(os.environ, {}, clear=True):
            message = database._explain("fe_sendauth: no password supplied")
        self.assertIn("db.example.com:5432:pistachio:team:<password>", message)

    @mock.patch("src.common.database.subprocess.run", side_effect=FileNotFoundError)
    def test_missing_psql_has_an_actionable_error(self, _run):
        with self.assertRaisesRegex(RuntimeError, "brew install postgresql@17"):
            database.query("SELECT 1;")


if __name__ == "__main__":
    unittest.main()
