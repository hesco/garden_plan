"""Bags in use and projected harvest on one chart (#274), perennials at the base of the harvest (#279).

The chart's series come from garden/model/budget.py's weeks, unchanged; the split into perennials and annuals is
the model's, so a GUI or the API can use it too."""
import datetime
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import model  # noqa: E402
from garden.model import budget  # noqa: E402
from garden.report import charts, content  # noqa: E402

ODS = os.path.join(ROOT, "tests", "fixtures", "garden_plan_2027.ods")


def import_fixture(data_folder):
    command = [sys.executable, "-m", "garden", "--data-dir", data_folder, "data", "import-ods", ODS, "-y", "-q"]
    subprocess.run(command, cwd=ROOT, check=True, capture_output=True)


class GrownAsPerennialTest(unittest.TestCase):
    def test_perennials_count_as_perennials(self):
        self.assertTrue(budget.grown_as_perennial("perennial"))

    def test_annuals_and_biennials_count_as_annuals(self):
        for kind in ("annual", "annual (biennial)", "biennial", "annual (perennial bulb)", None, ""):
            self.assertFalse(budget.grown_as_perennial(kind), kind)

    def test_a_tender_perennial_counts_the_way_the_gardener_grows_it(self):
        self.assertFalse(budget.grown_as_perennial("tender perennial (grown as annual)"))
        self.assertTrue(budget.counted_as_annual_by_default("tender perennial (grown as annual)"))

        self.assertTrue(budget.grown_as_perennial("tender perennial (kept over winter)"))
        self.assertFalse(budget.counted_as_annual_by_default("tender perennial (kept over winter)"))


class HarvestLagTest(unittest.TestCase):
    def planting(self, bags):
        return {"bags_to_plant": bags}

    def calculated(self, in_bag, first_harvest, kind="annual"):
        return {"counts_in_budget": 1, "in_bag_date": in_bag, "first_harvest_date": first_harvest,
                "annual_perennial": kind}

    def test_weighted_by_bags_and_without_perennials(self):
        day = datetime.date(2027, 4, 1)
        plantings = [self.planting(3), self.planting(1), self.planting(5)]
        calculated = [
            self.calculated(day, day + datetime.timedelta(weeks=8)),
            self.calculated(day, day + datetime.timedelta(weeks=16)),
            self.calculated(day - datetime.timedelta(days=900), day, "perennial"),
        ]

        self.assertEqual(budget.harvest_lag_weeks(plantings, calculated), 10)

    def test_none_without_dates(self):
        self.assertIsNone(budget.harvest_lag_weeks([self.planting(1)], [self.calculated(None, None)]))


class ChartAgainstTheModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-harvest-chart-")
        cls.data = os.path.join(cls.folder, "data")
        import_fixture(cls.data)

        cls.connection = sqlite3.connect(os.path.join(cls.data, "local", "garden.sqlite"))
        cls.connection.row_factory = sqlite3.Row
        inputs = model.plan_inputs.read_inputs(cls.connection)
        cls.results = model.calculate_from_inputs(inputs)
        cls.plan = content.PlanView(inputs, cls.results, cls.connection)
        cls.chart = content.bags_and_harvest_chart(cls.plan)

    @classmethod
    def tearDownClass(cls):
        cls.connection.close()
        shutil.rmtree(cls.folder)

    def test_the_same_weeks_and_values_as_the_budget(self):
        weeks = self.results.budget["weeks"]

        self.assertEqual(self.chart.weeks, [week["week_start"] for week in weeks])
        self.assertEqual(self.chart.bags, [week["bags_in_use_total"] for week in weeks])
        for perennial, annual, week in zip(self.chart.perennial_lb, self.chart.annual_lb, weeks):
            self.assertAlmostEqual(perennial + annual, week["projected_harvest_lb"], places=6)

    def test_perennials_share_is_the_models(self):
        summary = self.results.budget["summary"]
        weekly_perennial = sum(week["projected_harvest_perennial_lb"] for week in self.results.budget["weeks"])

        self.assertAlmostEqual(summary["projected_harvest_perennial_lb"], weekly_perennial, places=6)
        self.assertAlmostEqual(summary["perennial_share"],
                               summary["projected_harvest_perennial_lb"] / summary["projected_harvest_lb"], places=6)

    def test_the_lag_is_stated_as_an_estimate(self):
        self.assertRegex(self.chart.lag_note, r"^Estimate: harvest follows bags in use by about \d+ weeks")

    def test_tender_perennials_counted_as_annuals_are_named(self):
        self.assertIn("Jalapeno (variety TBD)", self.chart.counted_note)

    def test_it_draws(self):
        svg = charts.harvest_chart_svg(self.chart)

        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("bags in use (right axis)", svg)

    def test_the_cover_carries_it_and_the_perennial_share(self):
        cover = content.cover_page(self.plan, "2027 Grow-Bag Garden Plan", self.data, datetime.datetime(2026, 12, 18))
        labels = [fact.label for fact in cover.facts]

        self.assertIs(type(cover.harvest_chart), content.HarvestChart)
        self.assertIn("Projected harvest from perennials", labels)

        # right after the anticipated harvest (@hesco, 2026-12-18)
        anticipated = labels.index("Anticipated harvest, enabled plantings")
        self.assertEqual(labels[anticipated + 1], "Projected harvest from perennials")

    def test_the_cover_says_what_orange_italic_means_in_the_regular_color(self):
        from garden.report import render
        key = render.estimate_key_html([content.Fact("a", "b", estimate=True)])

        self.assertIn("Values in orange italic are estimates", key)
        self.assertNotIn("class='estimate'", key)
        self.assertEqual(render.estimate_key_html([content.Fact("a", "b")]), "")

    def test_the_budget_has_only_the_food_crops_chart_left(self):
        titles = [chart.title for chart in content.budget_charts(self.plan, self.results.budget["weeks"])]

        self.assertEqual(titles, ["Food crops in harvest by week"])


class NoPerennialsTest(unittest.TestCase):
    def test_no_perennial_facts_without_perennials(self):
        summary = {"projected_harvest_perennial_lb": 0, "perennial_share": 0.0}

        self.assertEqual(content.perennial_facts(summary), [])
        self.assertEqual(content.perennial_budget_facts(summary), [])


if __name__ == "__main__":
    unittest.main()
