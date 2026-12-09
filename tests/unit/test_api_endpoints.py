"""#52: the endpoints a GUI calls directly, without argparse or printing: dataops and the plant functions."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import dataops, db, paths, plant, schema      # noqa: E402
from garden.db import GardenError                         # noqa: E402
from test_data import ODS                                 # noqa: E402

KALE = "Kale (variety TBD)"


class ApiEndpointsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-api-")
        self.data = os.path.join(self.tmp, "data")
        rows, report = dataops.read_workbook(ODS)
        self.assertFalse([line for line in report if line.startswith("ERROR")])
        self.installed = dataops.install_workbook_rows(self.data, rows, ODS)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_import_dump_load_round_trip(self):
        self.assertIsNone(self.installed["backup"], "a new garden has nothing to back up")
        before = dataops.current_counts(self.data)
        self.assertGreater(before["plantings"], 100)

        dumped = dataops.dump_text(self.data)
        self.assertTrue(dumped["written"])
        self.assertEqual(dataops.stale_text(self.data), [])
        self.assertEqual(dataops.unsaved_changes(self.data), [])

        data, warnings = dataops.read_text(self.data)
        loaded = dataops.load_text(self.data, data)
        self.assertEqual(loaded["mode"], "replace")
        self.assertTrue(loaded["backup"])
        self.assertEqual(loaded["counts"], before)

    def test_query_is_read_only(self):
        connection = db.connect(self.data, readonly=True)
        try:
            columns, rows = dataops.query(connection, "SELECT COUNT(*) AS n FROM varieties")
            self.assertEqual(columns, ["n"])
            self.assertGreater(rows[0][0], 10)
            with self.assertRaises(GardenError):
                dataops.query(connection, "DELETE FROM varieties")
        finally:
            connection.close()

    def test_migrations_are_current(self):
        self.assertEqual(dataops.pending_migrations(self.data), (schema.SCHEMA_VERSION, []))
        self.assertEqual(dataops.migrate_database(self.data), {"backup": None, "done": []})

    def test_sheet_functions_without_a_workbook(self):
        from garden import sheet
        connection = db.connect(self.data, readonly=True)
        try:
            missing = os.path.join(self.tmp, "nowhere.ods")
            self.assertEqual(sheet.edits_not_pulled(connection, missing),
                             {"exists": False, "made_by_garden": False, "changes": []})
            with self.assertRaisesRegex(GardenError, "No workbook"):
                sheet.pull_status(connection, missing)
            with self.assertRaisesRegex(GardenError, "no build stamp"):
                sheet.pull_status(connection, ODS)                     # a workbook garden did not build
            with self.assertRaisesRegex(GardenError, "No template"):
                sheet.build_workbook(connection, self.data, missing, os.path.join(self.tmp, "out.ods"))
        finally:
            connection.close()

    def test_plant_enable_status_disable(self):
        connection = db.connect(self.data)
        try:
            crop, _ = plant.resolve(connection, KALE, paths.crop_reference(self.data))
            windows = plant.windows(connection, crop, plant.year_delta(connection))
            keys = plant.matching_windows(windows, start_method="transplant")
            self.assertTrue(all(key[1] == "transplant" for key in keys))
            with self.assertRaisesRegex(GardenError, "No XYZ99 window"):
                plant.matching_windows(windows, window="XYZ99")
            with self.assertRaisesRegex(GardenError, "need an --interval"):
                plant.enable_plan(connection, KALE, crop, keys[0], windows[keys[0]], 3, None)

            planned, new = plant.enable_plan(connection, KALE, crop, keys[0], windows[keys[0]], 1, None, bags=2)
            self.assertTrue(planned)
            self.assertEqual(new, [], "the fixture already has these kale rows: nothing new to add")
            with connection:
                connection.execute("UPDATE plantings SET bags_to_plant = 2 WHERE species_variety LIKE ?", (KALE + "%",))
            enabled = plant.enabled_rows(connection, KALE)
            self.assertTrue(enabled)

            planting_id = enabled[0][3]
            before = plant.set_status(connection, planting_id, "seeded", date="2026-12-01")
            self.assertTrue(before)
            status = connection.execute("SELECT status, planted_date_actual FROM plantings WHERE planting_id = ?",
                                        (planting_id,)).fetchone()
            self.assertEqual(status, ("seeded", "2026-12-01"))
            with self.assertRaisesRegex(GardenError, "status must be one of"):
                plant.set_status(connection, planting_id, "sprouting")

            changed = plant.disable_variety(connection, KALE)
            self.assertEqual(len(changed), len(enabled))
            self.assertEqual(plant.enabled_rows(connection, KALE), [])
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
