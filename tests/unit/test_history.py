"""Tests for the plan's history (#295): snapshots after every change, written by dulwich; listing and restoring."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
from garden import db, history                           # noqa: E402
from test_data import run, ODS                           # noqa: E402

PLANTINGS_HEADER = "species_variety,planting_id,row_type,planting_number,bags_to_plant\n"


class DescribeChangesTest(unittest.TestCase):
    """The commit message says what changed in the plan's own words."""

    def test_a_changed_value_is_named_with_its_planting(self):
        old = PLANTINGS_HEADER + "Kale — seed,kale|LSF27|0|direct,direct,1,4\n"
        new = PLANTINGS_HEADER + "Kale — seed,kale|LSF27|0|direct,direct,1,0\n"

        lines = history.describe_table_change("plantings", old, new)

        self.assertEqual(lines, ["Kale — seed #1: bags_to_plant 4 → 0"])

    def test_added_and_removed_rows(self):
        old = PLANTINGS_HEADER + "Kale — seed,kale|LSF27|0|direct,direct,1,4\n"
        new = PLANTINGS_HEADER + "Kale — seed,kale|LSF27|0|direct,direct,2,4\n"

        lines = history.describe_table_change("plantings", old, new)

        self.assertEqual(lines, ["Kale — seed #2: added", "Kale — seed #1: removed"])

    def test_one_change_is_the_subject_line(self):
        message = history.commit_message(["Kale — seed #1: bags_to_plant 4 → 0"], "garden plant bags u0001 0")

        self.assertTrue(message.startswith("Kale — seed #1: bags_to_plant 4 → 0\n\ngarden plant bags u0001 0"))

    def test_many_changes_are_counted_and_listed(self):
        message = history.commit_message(["a: added", "b: added"], "garden plant enable s0001")

        self.assertEqual(message.splitlines()[0], "2 changes to the plan")
        self.assertIn("b: added", message)

    def test_a_date_means_the_end_of_that_day(self):
        start_of_day = history.parse_moment("2026-12-17 00:00")

        self.assertEqual(history.parse_moment("2026-12-17") - start_of_day, 24 * 3600 - 1 - 59)
        self.assertIsNone(history.parse_moment("c9c11145"))


@unittest.skipUnless(history.available(), "dulwich is not installed")
class SnapshotTest(unittest.TestCase):
    """Snapshots through the real command line, in a garden imported from the 2027 fixture."""

    @classmethod
    def setUpClass(cls):
        cls.base = tempfile.mkdtemp(prefix="garden-history-base-")
        assert run("--data-dir", os.path.join(cls.base, "data"), "data", "import-ods", ODS, "-y", "-q")[0] == 0
        shutil.rmtree(os.path.join(cls.base, "data", history.STORE), ignore_errors=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.base)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-history-")
        self.data = os.path.join(self.tmp, "data")
        shutil.copytree(os.path.join(self.base, "data"), self.data)
        self.garden = lambda *words: run("--data-dir", self.data, *words)

        self.planting = self.first_planting()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def first_planting(self):
        connection = db.connect(self.data, readonly=True)
        try:
            return connection.execute("SELECT planting_id, bags_to_plant FROM plantings "
                                      "WHERE planting_id <> '' ORDER BY ord LIMIT 1").fetchone()
        finally:
            connection.close()

    def bags(self):
        connection = db.connect(self.data, readonly=True)
        try:
            return connection.execute("SELECT bags_to_plant FROM plantings WHERE planting_id = ? ORDER BY ord",
                                      (self.planting[0],)).fetchone()[0]
        finally:
            connection.close()

    def test_a_change_makes_a_snapshot_and_a_read_does_not(self):
        self.garden("plant", "bags", self.planting[0], "9", "--yes")
        after_change = history.entries(self.data)

        self.garden("plant", "templates")
        after_read = history.entries(self.data)

        self.assertEqual(len(after_change), 2)
        self.assertIn("bags_to_plant", after_change[0]["subject"])
        self.assertIn("→ 9", after_change[0]["subject"])
        self.assertEqual(len(after_read), len(after_change))

    def test_the_store_is_a_git_repository_git_can_read(self):
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        self.garden("plant", "bags", self.planting[0], "9", "--yes")

        log = subprocess.run(["git", "--git-dir", os.path.join(self.data, history.STORE), "log", "--format=%s"],
                             capture_output=True, text=True)

        self.assertEqual(log.returncode, 0, log.stderr)
        self.assertIn("→ 9", log.stdout)

    def test_restore_brings_the_plan_back_and_loses_nothing(self):
        self.garden("plant", "bags", self.planting[0], "9", "--yes")
        changed = history.entries(self.data)[0]
        self.garden("plant", "bags", self.planting[0], "3", "--yes")

        code, output, errors = self.garden("history", "restore", changed["short"], "--yes")

        self.assertEqual(code, 0, output + errors)
        self.assertEqual(self.bags(), 9)
        subjects = [entry["subject"] for entry in history.entries(self.data)]
        self.assertTrue(subjects[0].startswith("Restored the plan as it was on"))
        self.assertTrue(any("→ 3" in subject for subject in subjects))

    def test_commits_ignore_a_global_request_to_sign(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        with open(os.path.join(home, ".gitconfig"), "w") as config:
            config.write("[commit]\n\tgpgsign = true\n[gpg]\n\tformat = ssh\n")
        saved_home = os.environ.get("HOME")
        os.environ["HOME"] = home
        try:
            code, output, errors = self.garden("plant", "bags", self.planting[0], "9", "--yes")
        finally:
            os.environ["HOME"] = saved_home

        self.assertEqual(code, 0)
        self.assertNotIn("snapshot in the plan's history failed", output + errors)
        self.assertEqual(len(history.entries(self.data)), 2)


@unittest.skipUnless(history.available(), "dulwich is not installed")
class ScheduleTest(SnapshotTest):
    """Q1 on #295: on close by default; periodic after a number of changes or minutes; and on request."""

    def set_schedule(self, mode, changes=5, minutes=10):
        history.setting = lambda root, key: {"history.snapshot": mode, "history.changes": changes,
                                             "history.minutes": minutes}[key]

    def tearDown(self):
        history.setting = ORIGINAL_SETTING
        super().tearDown()

    def test_periodic_waits_for_enough_changes(self):
        self.set_schedule("periodic", changes=2)

        self.garden("plant", "bags", self.planting[0], "7", "--yes")
        after_one = len(history.entries(self.data))
        self.garden("plant", "bags", self.planting[0], "8", "--yes")
        after_two = len(history.entries(self.data))

        self.assertEqual((after_one, after_two), (1, 2))

    def test_periodic_keeps_old_changes_at_the_next_command(self):
        self.set_schedule("periodic", minutes=1)
        self.garden("plant", "bags", self.planting[0], "7", "--yes")
        pending = history.read_pending(self.data)
        pending["first"] -= 120
        with open(history.pending_path(self.data), "w") as pending_file:
            history.json.dump(pending, pending_file)

        self.garden("plant", "templates")

        self.assertEqual(len(history.entries(self.data)), 2)
        self.assertEqual(history.read_pending(self.data)["changes"], 0)

    def test_save_now_uses_the_message_and_takes_waiting_changes(self):
        self.set_schedule("periodic")
        self.garden("plant", "bags", self.planting[0], "7", "--yes")

        code, output, errors = self.garden("history", "save", "-m", "Seven bags, for now")

        self.assertEqual(code, 0, output + errors)
        newest = history.entries(self.data)[0]
        self.assertEqual(newest["subject"], "Seven bags, for now")
        self.assertIn("bags_to_plant", newest["message"])

    def test_close_keeps_what_is_waiting(self):
        self.set_schedule("periodic")
        self.garden("plant", "bags", self.planting[0], "7", "--yes")

        closed = history.close(self.data)

        self.assertIsNotNone(closed)
        self.assertIsNone(history.close(self.data))


ORIGINAL_SETTING = history.setting


if __name__ == "__main__":
    unittest.main()
