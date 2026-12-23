"""Find a crop lists varieties; Add opens a variety's plantings, in words, each with its code (#353)."""

import os
import tempfile
import unittest
from unittest import mock

from garden import api, db, paths, plant, plant_bags, samples


class PlantingWordsTest(unittest.TestCase):

    def test_weeks_before_a_frost(self):
        self.assertEqual(plant.planting_words("kale|LSF27|-21|transplant"),
                         "plant out 3 weeks before the last spring frost (2027)")

    def test_days_when_not_whole_weeks(self):
        self.assertEqual(plant.planting_words("kale|FFF27|-61|transplant"),
                         "plant out 61 days before the first fall frost (2027)")

    def test_at_the_frost_and_sown_direct(self):
        self.assertEqual(plant.planting_words("kale|LSF27|0|direct"), "sow direct at the last spring frost (2027)")

    def test_now(self):
        self.assertEqual(plant.planting_words("kale|NOW26|0|transplant"), "plant out now, this winter (2026)")

    def test_a_name_of_another_shape_comes_back_as_it_is(self):
        self.assertEqual(plant.planting_words("my own planting"), "my own planting")


class VarietyPlantingsTest(unittest.TestCase):

    def setUp(self):
        home = tempfile.mkdtemp()
        self.environment = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        self.environment.start()
        made = samples.make_sample("four-season")
        self.data_folder = os.path.join(made["folder"] if isinstance(made, dict) else made, "data")

    def tearDown(self):
        self.environment.stop()

    def plantings_of(self, variety):
        connection = db.connect(self.data_folder, readonly=True)
        try:
            return plant_bags.variety_plantings(connection, paths.crop_reference(self.data_folder), variety)
        finally:
            connection.close()

    def test_each_planting_has_its_words_and_no_machine_name_is_needed(self):
        offered = self.plantings_of("Kale (variety TBD)")

        self.assertTrue(offered["variety_code"])
        self.assertIn("plant out 3 weeks before the last spring frost (2027)",
                      [planting["words"] for planting in offered["plantings"]])
        self.assertTrue(all(planting["code"] for planting in offered["plantings"]))

    def test_set_bags_adds_a_named_varietys_planting_with_a_code(self):
        offered = self.plantings_of("Kale 'Dwarf Siberian'")
        first = offered["plantings"][0]
        self.assertFalse(first["in_plan"])

        done = api.set_planting_bags(self.data_folder, {"path": {"planting_id": first["planting_id"]}},
                                     {"bags": 2, "variety": "Kale 'Dwarf Siberian'"})

        self.assertTrue(done["added"])
        again = self.plantings_of("Kale 'Dwarf Siberian'")["plantings"][0]
        self.assertEqual((again["in_plan"], again["bags"]), (True, 2.0))
        self.assertTrue(again["code"])

    def test_the_route_takes_a_varietys_code(self):
        code = self.plantings_of("Kale (variety TBD)")["variety_code"]

        answer = api.get_variety_plantings(self.data_folder, {"path": {"variety": code}}, {})

        self.assertEqual(answer["variety"], "Kale (variety TBD)")


if __name__ == "__main__":
    unittest.main()
