"""#7: a planting's size is an amount in a unit (bag, sq_ft, row_ft, plants); bag gardens calculate as before."""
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
from garden import check, db, model, schema                 # noqa: E402
from garden.model import units                               # noqa: E402
from test_data import run, ODS                              # noqa: E402


class PlantCountTest(unittest.TestCase):
    calculated = {"plants_per_bag": 4, "spacing_in": 8}

    def plants(self, amount, unit):
        return units.plants_in({"bags_to_plant": amount, "unit": unit}, self.calculated)

    def test_each_unit(self):
        self.assertEqual(self.plants(3, "bag"), 12)
        self.assertEqual(self.plants(3, None), 12, "a blank unit is a bag")
        self.assertEqual(self.plants(32, "sq_ft"), 72)            # 32 x 144 / 8^2, a square grid until #99
        self.assertEqual(self.plants(16, "row_ft"), 24)           # 16 x 12 / 8
        self.assertEqual(self.plants(5, "plants"), 5)

    def test_no_spacing_counts_no_plants(self):
        self.assertEqual(units.plants_in({"bags_to_plant": 10, "unit": "sq_ft"}, {"spacing_in": None}), 0)


class UnitsInThePlanTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-units-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)
        self.connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.folder)

    def enabled_bag_row(self):
        return self.connection.execute(
            "SELECT ord, species_variety FROM plantings WHERE bags_to_plant > 0 AND row_type = 'direct sow' "
            "ORDER BY ord LIMIT 1").fetchone()

    def test_imported_rows_are_bags(self):
        units_found = {unit for (unit,) in self.connection.execute("SELECT DISTINCT unit FROM plantings")}
        self.assertEqual(units_found, {"bag"})

    def test_a_bed_planting_counts_plants_by_area_and_leaves_the_bag_budget(self):
        before = model.calculate(self.connection)
        row_ord, _ = self.enabled_bag_row()
        index = [o for (o,) in self.connection.execute("SELECT ord FROM plantings ORDER BY ord")].index(row_ord)
        bags_before = before.budget["bag_totals"]["peak_bags_in_use"]

        with self.connection:
            self.connection.execute("UPDATE plantings SET unit = 'sq_ft', bags_to_plant = 32 WHERE ord = ?",
                                    (row_ord,))
        after = model.calculate(self.connection)
        row = after.plantings[index]

        spacing = row["spacing_in"]
        expected_plants = 32 * 144 / (spacing * spacing)
        self.assertEqual(row["soil_gal"], None, "a bed is not a bag: no bag soil")
        self.assertGreater(row["qty_to_plant"], 0)
        self.assertGreaterEqual(row["qty_to_plant"], expected_plants)
        self.assertLessEqual(after.budget["bag_totals"]["peak_bags_in_use"], bags_before)

    def test_check_reports_an_unknown_unit(self):
        row_ord, variety = self.enabled_bag_row()
        with self.connection:
            self.connection.execute("UPDATE plantings SET unit = 'acre' WHERE ord = ?", (row_ord,))
        errors, _ = check.run(self.connection)
        self.assertTrue(any("unit 'acre'" in error for error in errors), errors)

    def test_enable_with_a_unit(self):
        """A variety not yet in the plan, so the rows are really added (the TBD arugula already is)."""
        code, out, err = run("--data-dir", self.data, "-y", "plant", "enable", "Arugula 'Wild Rocket'",
                             "--amount", "8", "--unit", "sq_ft", "--successions", "1")
        self.assertEqual(code, 0, out + err)
        self.assertIn("(8 sq ft each, status \"new\")", out)
        found = self.connection.execute("SELECT DISTINCT unit FROM plantings WHERE species_variety LIKE "
                                        "'Arugula ''Wild Rocket''%'").fetchall()
        self.assertEqual(found, [("sq_ft",)])

        code, out, err = run("--data-dir", self.data, "plant", "list", "--variety", "Arugula 'Wild Rocket'")
        self.assertEqual(code, 0, out + err)
        header, first_row = out.splitlines()[:2]
        self.assertTrue(header.startswith("species_variety,row_type,n,planting_id,bags,unit,"), header)
        self.assertIn(",8.0,sq_ft,", first_row)

        code, out, err = run("--data-dir", self.data, "plant", "list", "--variety", "Beets (variety TBD)")
        self.assertIn(",bag,", out.splitlines()[1])                 # imported rows: a blank unit reads as bag

    def test_text_from_before_units_loads_as_bags(self):
        run("--data-dir", self.data, "data", "dump")
        plantings_csv = os.path.join(self.data, "local", "plan", "plantings.csv")
        with open(plantings_csv, encoding="utf-8") as text:
            lines = text.read().splitlines()
        header = lines[0].split(",")
        keep = [index for index, name in enumerate(header) if name not in ("unit", "space")]
        import csv
        import io
        rows = list(csv.reader(io.StringIO("\n".join(lines))))
        with open(plantings_csv, "w", encoding="utf-8", newline="") as text:
            csv.writer(text, lineterminator="\n").writerows([[row[i] for i in keep] for row in rows])

        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "load")
        self.assertEqual(code, 0, out + err)
        connection = db.connect(self.data, readonly=True)
        try:
            blank = connection.execute("SELECT COUNT(*) FROM plantings WHERE unit IS NULL").fetchone()[0]
            results = model.calculate(connection)
        finally:
            connection.close()
        self.assertGreater(blank, 0, "the old text has no unit column")
        self.assertAlmostEqual(results.budget["bag_totals"]["total_cost"], 1130.6225, places=4,
                               msg="blank units are bags: the Budget is unchanged")


class SchemaTest(unittest.TestCase):
    def test_version_and_migration(self):
        self.assertGreaterEqual(schema.SCHEMA_VERSION, 4)          # later versions add to it (#106: 5)
        self.assertIn("UPDATE plantings SET unit = 'bag' WHERE unit IS NULL", schema.MIGRATIONS[4])


if __name__ == "__main__":
    unittest.main()
