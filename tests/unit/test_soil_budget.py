"""#495: soil is its own part of the shopping list and the budget, like bags and seed."""
import dataclasses
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from garden import db, model, shop, webview, window_gardens  # noqa: E402
from garden.model import inputs as plan_inputs  # noqa: E402
from garden.model import shopping  # noqa: E402


class SoilBudgetTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-495-")
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)

        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "spring")
        self.shopping = shop.shopping_for_garden(self.window.data_folder)

    def test_soil_has_a_line_for_the_new_bags_and_one_for_the_top_up(self):
        purposes = [line.purpose for line in self.shopping.soil]
        new_bags, topup = self.shopping.soil

        self.assertEqual(["for the new bags", "yearly top-up of the bags in use"], purposes)
        self.assertAlmostEqual(self.shopping.soil_new_cu_ft, new_bags.cubic_feet)
        self.assertAlmostEqual(self.shopping.soil_topup_cost, topup.cost)
        self.assertIsNotNone(new_bags.first_needed)

    def test_the_budget_adds_up_to_the_total(self):
        budget = self.shopping.budget

        self.assertEqual({"bags", "soil", "seed"}, set(budget))
        self.assertAlmostEqual(self.shopping.total_priced, sum(budget.values()))
        self.assertAlmostEqual(budget["soil"], sum(line.cost for line in self.shopping.soil))

    def test_the_window_shows_soil_between_bags_and_seed_and_a_budget(self):
        page = webview.render("/shop", self.window)[1]

        self.assertLess(page.index("<h2>Bags</h2>"), page.index("<h2>Soil</h2>"))
        self.assertLess(page.index("<h2>Soil</h2>"), page.index("<h2>Seed</h2>"))
        self.assertIn("yearly top-up of the bags in use", page)
        self.assertIn("<table id='budget'>", page)
        self.assertIn("<td>Soil</td><td class='num'>%s</td>" % shop.money(self.shopping.budget["soil"]), page)

    def test_without_a_soil_price_it_says_so_and_still_lists_the_soil(self):
        settings = dataclasses.replace(self.inputs().settings, soil_cost_per_cu_ft=0)
        inputs = dataclasses.replace(self.inputs(), settings=settings)

        unpriced = shopping.shopping_list(inputs, self.results())

        self.assertEqual([None, None], [line.cost for line in unpriced.soil])
        self.assertGreater(unpriced.soil[0].cubic_feet, 0)
        self.assertIn("soil for the new bags: no price on Settings (soil_cost_per_cu_ft_usd)", unpriced.missing_prices)
        self.assertEqual(0, unpriced.budget["soil"])

    def inputs(self):
        connection = db.connect(self.window.data_folder, readonly=True)
        try:
            return plan_inputs.read_inputs(connection)
        finally:
            connection.close()

    def results(self):
        return model.calculate_from_inputs(self.inputs())


if __name__ == "__main__":
    unittest.main()
