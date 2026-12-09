"""#14 (garden plant rollover): carry a plan into a new garden for a later year."""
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
from garden import db, rollover                            # noqa: E402
from garden.db import GardenError                          # noqa: E402
from test_data import run                                  # noqa: E402

KALE = "Kale (variety TBD)"


class RolloverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-rollover-"))
        home = os.path.join(self.tmp, "home")
        patcher = mock.patch.dict(os.environ, {"HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GARDEN_HOME", None)
        self.old = os.path.join(self.tmp, "garden_plan_2027")
        self.data = os.path.join(self.old, "data")
        self.garden("init", self.old, "--year", "2027", "--zone", "7b", "--non-interactive", "--no-default",
                    "--no-link")
        self.garden("--data-dir", self.data, "plant", "enable", KALE, "--bags", "2", "-y")
        self.garden("--data-dir", self.data, "plant", "enable", "Asparagus crowns", "--bags", "1", "-y")
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        connection.execute("UPDATE plantings SET status = 'seeded', planted_date_actual = '2026-11-29' "
                           "WHERE species_variety LIKE 'Kale%'")
        connection.execute("UPDATE varieties SET spacing_in = 15 WHERE variety = ?", (KALE,))     # a correction
        connection.commit()
        connection.close()
        self.garden("--data-dir", self.data, "data", "dump")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def garden(self, *arguments):
        code, out, error = run(*arguments)
        self.assertIn(code, (0, 3), out + error)
        return out

    def new_rows(self, target, sql):
        connection = db.connect(os.path.join(target, "data"), readonly=True)
        try:
            return connection.execute(sql).fetchall()
        finally:
            connection.close()

    def test_rollover_moves_anchors_and_resets_progress(self):
        target = os.path.join(self.tmp, "garden_plan_2028")
        result = rollover.rollover(self.data, target, 2028)
        self.assertEqual((result["from_year"], result["year"], result["carried"]), (2027, 2028, 1))
        self.assertEqual(result["perennials_left"], ["Asparagus crowns"])

        rows = self.new_rows(target, "SELECT planting_id, anchor, status, planted_date_actual, bags_to_plant "
                                     "FROM plantings")
        self.assertEqual(rows, [("kale|NOW27|0|transplant", "NOW27", "planned", None, 2)])
        anchors = dict(self.new_rows(target, "SELECT a, b FROM settings WHERE a IN ('NOW27', 'LSF28')"))
        self.assertEqual(sorted(anchors), ["LSF28", "NOW27"])

    def test_the_new_garden_keeps_your_corrections_and_answers(self):
        target = os.path.join(self.tmp, "next")
        rollover.rollover(self.data, target, 2028)
        self.assertEqual(self.new_rows(target, "SELECT spacing_in FROM varieties WHERE variety = 'Kale (variety TBD)'"),
                         [(15,)])
        with open(os.path.join(target, "garden.toml"), encoding="utf-8") as settings:
            text = settings.read()
        self.assertIn("year = 2028", text)
        self.assertIn('zone = "7b"', text)

    def test_options_and_refusals(self):
        target = os.path.join(self.tmp, "with_perennials")
        result = rollover.rollover(self.data, target, 2028, include_perennials=True)
        self.assertEqual((result["carried"], result["perennials_left"]), (2, []))
        with self.assertRaisesRegex(GardenError, "later year"):
            rollover.rollover(self.data, os.path.join(self.tmp, "x"), 2027)
        with self.assertRaisesRegex(GardenError, "already a garden"):
            rollover.rollover(self.data, target, 2029)

    def test_stale_text_is_refused(self):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        connection.execute("UPDATE varieties SET spacing_in = 16 WHERE variety = ?", (KALE,))
        connection.commit()
        connection.close()
        with self.assertRaisesRegex(GardenError, "garden data dump"):
            rollover.rollover(self.data, os.path.join(self.tmp, "y"), 2028)

    def test_command_default_folder(self):
        out = self.garden("--data-dir", self.data, "plant", "rollover", "2028")
        self.assertIn("garden_plan_2028", out)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "garden_plan_2028", "garden.toml")))


if __name__ == "__main__":
    unittest.main()
