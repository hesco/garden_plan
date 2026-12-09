"""#113: a garden with only the shared data (no Settings, no first weeks) is not an error for commands that change only
shared data. `seed apply` and `data dump` used to write their data and then exit 1 on the plan's calculation."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from test_data import run                                   # noqa: E402

RECORD = "victoryseeds-com-texas-early-grano-502-prr-onion.json"


class NoPlanYetTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-no-plan-")
        self.data = os.path.join(self.folder, "data")
        shutil.copytree(os.path.join(ROOT, "data"), self.data,
                        ignore=shutil.ignore_patterns("local", "zones", "__pycache__"))
        code, _, error = run("--data-dir", self.data, "data", "load", "-y", "-q")
        self.assertEqual(code, 0, error)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def seed_cost_labels(self):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        try:
            return [label for (label,) in connection.execute(
                "SELECT packet_label FROM seed_costs WHERE vendor = 'Victory Seed Company' ORDER BY ord")]
        finally:
            connection.close()

    def test_seed_apply_saves_and_exits_ok_with_a_note(self):
        record = os.path.join(self.data, "seeds", "records", RECORD)
        code, out, error = run("--data-dir", self.data, "seed", "apply", "--update", record)

        self.assertEqual(code, 0, error)
        self.assertIn("seed costs rows added", out)
        self.assertIn("plan not calculated: Settings has no value", out)
        self.assertTrue(self.seed_cost_labels(), "the record's prices are saved")

    def test_data_dump_writes_shared_data_with_a_note(self):
        costs = os.path.join(self.data, "seeds", "costs.csv")
        os.remove(costs)                                     # something for the dump to write

        code, out, error = run("--data-dir", self.data, "data", "dump")

        self.assertEqual(code, 0, error)
        self.assertIn("plan not calculated", out)
        self.assertTrue(os.path.exists(costs))

    def test_plan_commands_still_stop(self):
        code, _, error = run("--data-dir", self.data, "data", "calculate")
        self.assertNotEqual(code, 0)
        self.assertIn("Settings has no value", error)


if __name__ == "__main__":
    unittest.main()
