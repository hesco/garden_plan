"""#71: export a garden's corrections to the shared data as a patch; apply it in a checkout's data/."""
import json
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
from garden import db, paths, shared_patch, textio         # noqa: E402
from garden.db import GardenError                          # noqa: E402
from test_data import run                                  # noqa: E402

KALE = "Kale (variety TBD)"


class SharedPatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="garden-shared-"))
        home = os.path.join(self.tmp, "home")
        patcher = mock.patch.dict(os.environ, {"HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config")})
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("GARDEN_HOME", None)
        code, out, error = run("init", os.path.join(self.tmp, "garden"), "--non-interactive", "--no-default",
                               "--no-link")
        self.assertEqual(code, 0, out + error)
        self.data = os.path.join(self.tmp, "garden", "data")
        self.checkout_data = os.path.join(self.tmp, "checkout", "data")      # a copy of the program's data/
        shutil.copytree(paths.shipped_data(), self.checkout_data, ignore=shutil.ignore_patterns("local", "zones"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def correct(self, sql, *parameters):
        connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))
        connection.execute(sql, parameters)
        connection.commit()
        connection.close()

    def export(self):
        connection = db.connect(self.data, readonly=True)
        try:
            return shared_patch.export_patch(connection, self.data)
        finally:
            connection.close()

    def test_an_unchanged_garden_gives_an_empty_patch(self):
        patch = self.export()
        self.assertEqual((patch["tables"], patch["crop_reference"]), ({}, {}))

    def test_one_correction_is_one_changed_row_and_applies_exactly(self):
        self.correct("UPDATE varieties SET spacing_in = 15 WHERE variety = ?", KALE)
        patch = self.export()
        self.assertEqual(shared_patch.patch_summary(patch), {"varieties": (0, 1, 0)})
        self.assertEqual(patch["tables"]["varieties"]["changed"][0]["columns"], {"spacing_in": [12, 15]})

        path = textio.table_path("varieties", self.checkout_data)
        with open(path, encoding="utf-8") as before_file:
            before = before_file.read().splitlines()
        result = shared_patch.apply_patch(json.loads(json.dumps(patch, default=str)), self.checkout_data)
        self.assertEqual((result["applied"], result["conflicts"]), ({"varieties": 1}, []))
        with open(path, encoding="utf-8") as after_file:
            after = after_file.read().splitlines()
        changed_lines = [index for index, (old, new) in enumerate(zip(before, after)) if old != new]
        self.assertEqual(len(before), len(after))
        self.assertEqual(len(changed_lines), 1, "exactly the kale row")
        self.assertIn(",15,", after[changed_lines[0]])

    def test_added_rows_and_aliases(self):
        self.correct("INSERT INTO seed_vendors (vendor, website) VALUES ('Test Seeds', 'https://test.example')")
        reference_path = os.path.join(self.data, "crops", "crop_reference.json")
        with open(reference_path, encoding="utf-8") as reference_file:
            reference = json.load(reference_file)
        reference["aliases_to_rows"]["lacinato"] = KALE
        with open(reference_path, "w", encoding="utf-8") as reference_file:
            json.dump(reference, reference_file)

        patch = self.export()
        self.assertEqual(shared_patch.patch_summary(patch), {"seed_vendors": (1, 0, 0), "crop_reference": (0, 1)})
        result = shared_patch.apply_patch(patch, self.checkout_data)
        self.assertEqual(result["applied"], {"seed_vendors": 1, "crop_reference": 1})
        vendors = [row["vendor"] for row in shared_patch.rows_from_text("seed_vendors", self.checkout_data)]
        self.assertIn("Test Seeds", vendors)

    def test_a_value_changed_on_both_sides_is_a_conflict(self):
        self.correct("UPDATE varieties SET spacing_in = 15 WHERE variety = ?", KALE)
        patch = self.export()
        patch["tables"]["varieties"]["changed"][0]["columns"]["spacing_in"][0] = 9     # the checkout moved on
        rows = shared_patch.rows_from_text("varieties", self.checkout_data)
        for row in rows:
            if row["variety"] == KALE:
                row["spacing_in"] = 10
        with open(textio.table_path("varieties", self.checkout_data), "w", encoding="utf-8", newline="") as file:
            file.write(shared_patch.rendered("varieties", rows))
        result = shared_patch.apply_patch(patch, self.checkout_data, dry_run=True)
        self.assertEqual(result["applied"], {})
        self.assertIn("spacing_in changed here", result["conflicts"][0])

    def test_refusals(self):
        with self.assertRaisesRegex(GardenError, "not a garden shared-data patch"):
            shared_patch.apply_patch({"format": 99}, self.checkout_data)
        connection = db.connect(self.data, readonly=True)
        try:
            with self.assertRaisesRegex(GardenError, "nothing to compare"):
                shared_patch.export_patch(connection, self.data, shipped_folder=self.data)
        finally:
            connection.close()

    def test_commands(self):
        self.correct("UPDATE varieties SET spacing_in = 15 WHERE variety = ?", KALE)
        patch_path = os.path.join(self.tmp, "patch.json")
        code, out, error = run("--data-dir", self.data, "data", "export-shared", "-o", patch_path)
        self.assertEqual(code, 0, out + error)
        code, out, error = run("--data-dir", self.checkout_data, "data", "import-shared", patch_path)
        self.assertIn("Dry run", out)
        code, out, error = run("--data-dir", self.checkout_data, "data", "import-shared", patch_path, "--yes")
        self.assertIn("Applied 1 change(s) to varieties", out)


if __name__ == "__main__":
    unittest.main()
