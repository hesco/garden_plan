"""#211 (the alpha part): gardens live one folder each in Documents/garden_plans, named for a URL-safe form of the
garden's name; the name itself is kept as written."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import init, paths                           # noqa: E402


class GardenSlugTest(unittest.TestCase):
    def test_names_become_url_safe_folder_names(self):
        self.assertEqual(paths.garden_slug("backyard"), "backyard")
        self.assertEqual(paths.garden_slug("Mom's yard"), "moms_yard")
        self.assertEqual(paths.garden_slug("Community Garden, plot 12"), "community_garden_plot_12")
        self.assertEqual(paths.garden_slug("Neighbor down the street"), "neighbor_down_the_street")
        self.assertEqual(paths.garden_slug("Jardín de la señora"), "jardin_de_la_senora")
        self.assertEqual(paths.garden_slug("  --  "), "garden")

    def test_a_name_is_not_a_path(self):
        self.assertTrue(paths.is_garden_name("Mom's yard"))
        self.assertFalse(paths.is_garden_name("./here"))
        self.assertFalse(paths.is_garden_name("~/plot"))
        self.assertFalse(paths.is_garden_name("."))


class GardenTargetTest(unittest.TestCase):
    def test_a_name_goes_in_the_gardens_folder_and_a_folder_where_it_says(self):
        gardens = paths.gardens_dir()

        self.assertEqual(init.garden_target("Mom's yard"), (os.path.join(gardens, "moms_yard"), "Mom's yard"))
        self.assertEqual(init.garden_target(None), (os.path.join(gardens, "my_garden"), "My garden"))
        self.assertEqual(init.garden_target("/srv/plots/east/", "East plot"), ("/srv/plots/east", "East plot"))
        self.assertEqual(init.garden_target("/srv/plots/east"), ("/srv/plots/east", "east"))

    def test_the_gardens_folder_is_in_documents(self):
        self.assertEqual(os.path.basename(paths.gardens_dir()), "garden_plans")
        self.assertEqual(paths.recommend()["workspace"][0], os.path.join(paths.gardens_dir(), "my_garden"))


if __name__ == "__main__":
    unittest.main()
