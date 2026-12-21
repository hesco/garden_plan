"""#454: a variety needs a bag size, root depth and plants per bag to take its place in the plan. A row without them
never fills another's blanks, a --base without them warns, and `garden data check` names any variety missing them."""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))
from garden import check, seed  # noqa: E402
from test_data import run        # noqa: E402

FULL = {"bag_size_min_gal": 3, "bag_size_preferred_gal": 5, "root_depth_in": 8, "plants_per_bag": 3}
EMPTY = {"bag_size_min_gal": None, "bag_size_preferred_gal": "", "root_depth_in": None, "plants_per_bag": None}


class ResolveProfileTest(unittest.TestCase):

    def test_a_same_crop_row_without_planning_values_is_passed_over(self):
        varieties = {"Green 'Joi Choi'": dict(EMPTY, variety="Green 'Joi Choi'"),
                     "Green 'Vit'": dict(EMPTY, variety="Green 'Vit'")}

        profile = seed.resolve_profile(["Green 'Vit'"], varieties, {}, exclude="Green 'Vit'")

        self.assertIsNone(profile)

    def test_a_same_crop_row_with_them_is_still_chosen(self):
        varieties = {"Pea 'Oregon Giant'": dict(FULL, variety="Pea 'Oregon Giant'"),
                     "Pea 'Sugar Daddy Snap'": dict(EMPTY, variety="Pea 'Sugar Daddy Snap'")}

        profile = seed.resolve_profile(["Pea"], varieties, {}, exclude="Pea 'Sugar Daddy Snap'")

        self.assertEqual("Pea 'Oregon Giant'", profile.name)


class BaseWarningsTest(unittest.TestCase):

    def test_a_base_with_blanks_of_its_own_warns(self):
        profile = seed.Profile("row", "Green 'Vit'", dict(EMPTY))

        warnings = seed.base_warnings(profile, "Green 'Joi Choi'", "Green 'Vit'")

        self.assertEqual(1, len(warnings))
        self.assertIn("has no bag_size_min_gal, bag_size_preferred_gal, root_depth_in, plants_per_bag", warnings[0])

    def test_a_base_filled_from_the_variety_warns_of_the_circle(self):
        values = dict(FULL, date_confidence="blanks filled from workbook row 'Green 'Joi Choi'' (unverified)")
        profile = seed.Profile("row", "Green 'Vit'", values)

        warnings = seed.base_warnings(profile, "Green 'Joi Choi'", "Green 'Vit'")

        self.assertEqual(1, len(warnings))
        self.assertIn("in a circle", warnings[0])

    def test_a_good_base_and_no_base_say_nothing(self):
        profile = seed.Profile("row", "Bok choy (variety TBD)", dict(FULL))

        self.assertEqual([], seed.base_warnings(profile, "Green 'Joi Choi'", "Bok choy (variety TBD)"))
        self.assertEqual([], seed.base_warnings(profile, "Green 'Joi Choi'", None))


class DataCheckTest(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-454-")
        self.data = os.path.join(self.folder, "data")
        shutil.copytree(os.path.join(ROOT, "data"), self.data, ignore=shutil.ignore_patterns("local"))
        code, _, error = run("--data-dir", self.data, "data", "load", "-q")
        self.assertEqual(0, code, error)
        self.connection = sqlite3.connect(os.path.join(self.data, "local", "garden.sqlite"))

    def tearDown(self):
        self.connection.close()
        shutil.rmtree(self.folder)

    def planning_warnings(self):
        _errors, warnings = check.run(self.connection)
        return [warning for warning in warnings if warning.startswith("variety ")]

    def test_the_shipped_varieties_all_have_planning_values(self):
        self.assertEqual([], self.planning_warnings())

    def test_a_variety_without_them_is_named(self):
        self.connection.execute("UPDATE varieties SET root_depth_in = NULL WHERE variety = 'Green ''Vit'''")

        self.assertEqual(["variety \"Green 'Vit'\": no root_depth_in; fill them with "
                          "`garden seed fill --variety \"Green 'Vit'\" --crop CROP`"], self.planning_warnings())


if __name__ == "__main__":
    unittest.main()
