"""Tests for #307: importing a workbook keeps the crops garden ships that the workbook doesn't list."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
from garden import dataops, db, paths, textio, workspace       # noqa: E402
from test_data import ODS                                       # noqa: E402


def shipped_varieties():
    header, rows = textio.read_table("varieties", paths.shipped_data())
    return {row[header.index("variety")] for row in rows}


def varieties_in(data_folder):
    connection = db.connect(data_folder, readonly=True)
    try:
        return {row[0] for row in connection.execute("SELECT variety FROM varieties")}
    finally:
        connection.close()


class ImportKeepsShippedCropsTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="garden-307-")
        self.saved_environment = dict(os.environ)
        os.environ.update(HOME=self.tmp, XDG_CONFIG_HOME=os.path.join(self.tmp, ".config"))
        self.data = workspace.create(os.path.join(self.tmp, "g"), {"plan.year": 2027}, set_default=False)["data"]
        self.workbook_rows, _ = dataops.read_workbook(ODS)
        self.workbook_varieties = {dataops.key_of("varieties", row)[0] for row in self.workbook_rows["varieties"]}

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved_environment)
        shutil.rmtree(self.tmp)

    def test_shipped_crops_the_workbook_lacks_are_kept(self):
        missing = shipped_varieties() - self.workbook_varieties
        self.assertTrue(missing, "the fixture should lack some shipped crop, or this test proves nothing")

        installed = dataops.install_workbook_rows(self.data, self.workbook_rows, ODS)

        self.assertEqual(set(installed["kept_shipped"]), missing)
        self.assertLessEqual(missing | self.workbook_varieties, varieties_in(self.data))

    def test_their_planting_templates_come_too(self):
        header, shipped_templates = textio.read_table("planting_templates", paths.shipped_data())
        templated = {row[header.index("species_variety")].split(" — ")[0] for row in shipped_templates}

        installed = dataops.install_workbook_rows(self.data, self.workbook_rows, ODS)

        connection = db.connect(self.data, readonly=True)
        for kept in set(installed["kept_shipped"]) & templated:
            templates = connection.execute("SELECT COUNT(*) FROM planting_templates WHERE species_variety LIKE ?",
                                           (kept + " — %",)).fetchone()[0]
            self.assertGreater(templates, 0, kept)
        connection.close()

    def test_a_crop_deleted_from_the_garden_stays_deleted(self):
        deleted = sorted(shipped_varieties() - self.workbook_varieties)[0]
        connection = sqlite3.connect(db.db_path(self.data))
        connection.execute("DELETE FROM varieties WHERE variety = ?", (deleted,))
        connection.commit()
        connection.close()

        installed = dataops.install_workbook_rows(self.data, self.workbook_rows, ODS)

        self.assertNotIn(deleted, installed["kept_shipped"])
        self.assertNotIn(deleted, varieties_in(self.data))

    def test_the_workbook_wins_where_both_have_a_crop(self):
        shared = sorted(shipped_varieties() & self.workbook_varieties)[0]

        installed = dataops.install_workbook_rows(self.data, self.workbook_rows, ODS)

        self.assertNotIn(shared, installed["kept_shipped"])


if __name__ == "__main__":
    unittest.main()
