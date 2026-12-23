"""#354: what the plan feeds and when: GET /plan (plantings with dates, the harvest by week, the budget) and GET /gaps
(the hungry weeks and what would fill them), estimates marked; the window's By week page."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, plan_by_week, webview, window_gardens  # noqa: E402


class PlanByWeekTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory(prefix="garden-354-")
        environment = {"HOME": cls.home.name, "XDG_CONFIG_HOME": os.path.join(cls.home.name, ".config"),
                       "USERPROFILE": cls.home.name}
        cls.patcher = mock.patch.dict(os.environ, environment)
        cls.patcher.start()
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        cls.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(cls.window, "four-season")

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()
        cls.home.cleanup()

    def call(self, path, query=None):
        return api.handle("GET", "/api/v1" + path, self.window.data_folder, query, {}, window=self.window)

    def test_the_plan_gives_plantings_with_dates_weeks_and_the_budget(self):
        status, plan = self.call("/plan")

        self.assertEqual(200, status, plan)
        self.assertTrue(plan["plantings"])
        self.assertTrue(any(planting.get("first_harvest_date") for planting in plan["plantings"]))
        week = plan["weeks"][0]
        for field in ("week_start", "harvest_lb", "perennial_lb", "annual_lb", "bags_in_use", "gap"):
            self.assertIn(field, week)
        self.assertGreater(sum(week["harvest_lb"] for week in plan["weeks"]), 0)
        self.assertIn("summary", plan["budget"])

    def test_estimates_are_marked(self):
        status, plan = self.call("/plan")

        self.assertEqual(200, status)
        self.assertIn("harvest_lb", plan["estimates"]["week_fields"])
        self.assertIn("zone 8b", plan["estimates"]["origin"])
        self.assertTrue(all(isinstance(planting["estimated"], list) for planting in plan["plantings"]))
        self.assertTrue(any(planting["estimated"] for planting in plan["plantings"]))

    def test_the_gaps_are_runs_of_weeks_with_their_candidates(self):
        status, gaps = self.call("/gaps")

        self.assertEqual(200, status, gaps)
        self.assertTrue(gaps["runs"])
        run = gaps["runs"][0]
        for field in ("first_week", "weeks", "kind", "candidates"):
            self.assertIn(field, run)
        self.assertIn("pounds_per_bag_in_gap", gaps["estimates"]["candidate_fields"])

    def test_both_routes_are_described_in_openapi(self):
        status, described = self.call("/openapi.json")

        self.assertEqual(200, status)
        self.assertIn("/api/v1/plan", described["paths"])
        self.assertIn("/api/v1/gaps", described["paths"])

    def test_the_by_week_page_draws_the_weeks_and_says_they_are_estimates(self):
        status, page = webview.render("/weeks", self.window)

        self.assertEqual(200, status)
        self.assertIn("id='weeks-chart'", page)
        self.assertIn("harvest, lb per week", page)
        self.assertIn("bags in use", page)
        self.assertIn("nothing to eat", page)
        self.assertIn("Every pound here is an estimate", page)
        self.assertIn("Hungry weeks", page)
        self.assertLess(page.index(">Plan<"), page.index(">Harvest by Week<"))
        self.assertIn("Projected Harvest and Bags in Use by Week", page)


    def test_without_matplotlib_the_page_falls_back_to_plain_bars(self):
        with mock.patch.object(plan_by_week, "harvest_chart_svg", return_value=None):
            status, page = webview.render("/weeks", self.window)

        self.assertEqual(200, status)
        self.assertIn("class='weeks'", page)


if __name__ == "__main__":
    unittest.main()
