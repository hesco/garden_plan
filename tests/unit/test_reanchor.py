"""#40: moving the plan when the frost dates change (garden.reanchor). Stdlib only, no LibreOffice."""
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import config, paths, reanchor                  # noqa: E402
from test_data import run                                   # noqa: E402


class ReanchorTest(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.realpath(tempfile.mkdtemp(prefix="garden-reanchor-"))
        self.environment = mock.patch.dict(os.environ, {"HOME": os.path.join(self.folder, "home"),
                                                        "XDG_CONFIG_HOME": os.path.join(self.folder, "home", ".config")})
        self.environment.start()
        os.environ.pop("GARDEN_HOME", None)
        self.garden = os.path.join(self.folder, "garden")
        code, _, error = run("init", self.garden, "--non-interactive", "--no-default", "--no-link", "--year", "2027",
                             "--last-spring-frost", "03-20", "--first-fall-frost", "11-15")
        self.assertEqual(code, 0, error)
        self.data = os.path.join(self.garden, "data")
        for window, bags in (("LSF27", "2"), ("FFF27", "1")):
            code, _, error = run("--data-dir", self.data, "plant", "enable", "Beets (variety TBD)", "--window", window,
                                 "--bags", bags, "--yes")
            self.assertEqual(code, 0, error)
        self.config_path = os.path.join(self.garden, paths.CONFIG_NAME)

    def tearDown(self):
        self.environment.stop()
        shutil.rmtree(self.folder)

    def connect(self):
        return sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))

    def test_preview_lists_the_moves_and_writes_nothing(self):
        connection = self.connect()
        try:
            report = reanchor.preview(connection, config.read(self.config_path), {"site.last_spring_frost": "04-01"})
        finally:
            connection.close()

        self.assertEqual([(change.name, change.days) for change in report.anchor_changes], [("LSF27", 12), ("LSF28", 12)])
        self.assertEqual(len(report.moved), 3)
        first = report.moved[0]
        self.assertEqual((first.action, first.old_date, first.new_date),
                         ("sow", datetime.date(2027, 2, 20), datetime.date(2027, 3, 4)))
        self.assertEqual(report.on_other_anchors, 2)              # the two FFF27 Beets rows
        text = "\n".join(reanchor.describe(report))
        self.assertIn("LSF27  2027-03-20 -> 2027-04-01  (+12 days)", text)
        self.assertEqual(config.read(self.config_path)["site"]["last_spring_frost"], "03-20")

    def test_fall_frost_moves_only_fall_plantings(self):
        connection = self.connect()
        try:
            report = reanchor.preview(connection, config.read(self.config_path), {"site.first_fall_frost": "11-01"})
        finally:
            connection.close()
        self.assertEqual([change.name for change in report.anchor_changes], ["FFF27"])
        self.assertTrue(all("FFF27" in move.planting_id for move in report.moved))

    def test_zone_and_latitude_move_nothing(self):
        connection = self.connect()
        try:
            report = reanchor.preview(connection, config.read(self.config_path), {"site.zone": "7a", "site.latitude": 40.0})
        finally:
            connection.close()
        self.assertFalse(report.moves_anything)
        self.assertTrue(any("no planting dates move" in note for note in report.notes))
        self.assertTrue(any("Latitude" in note for note in report.notes))

    def test_apply_moves_settings_garden_toml_and_text(self):
        code, out, error = run("--data-dir", self.data, "config", "set", "site.last_spring_frost", "04-01", "--yes")
        self.assertEqual(code, 0, error)
        self.assertIn("Plantings that move (3)", out)

        connection = self.connect()
        try:
            anchor = connection.execute("SELECT b FROM settings WHERE a = 'LSF27'").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(anchor, "2027-04-01")
        self.assertEqual(config.read(self.config_path)["site"]["last_spring_frost"], "04-01")
        self.assertEqual(run("--data-dir", self.data, "data", "dump", "--check")[0], 0)

        with open(os.path.join(self.data, "local", "calculated", "plantings.csv"), encoding="utf-8") as calculated:
            self.assertIn("2027-03-04", calculated.read())        # Beets #1: LSF27 - 28 days, recalculated


if __name__ == "__main__":
    unittest.main()
