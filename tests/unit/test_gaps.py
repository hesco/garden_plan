"""#119: hungry gaps. The weeks with no enabled food crop in harvest (the Budget's GAP weeks), the disabled plantings
that would fill them, and `garden plant bags` to enable one."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))                   # helpers: model_expected, seed_fixture
sys.path.insert(0, os.path.join(ROOT, "tests", "unit"))           # other unit tests: test_data
from garden import db, model, plant_bags, plant_gaps      # noqa: E402
from garden.model import gaps, inputs as plan_inputs      # noqa: E402
from test_data import run, ODS                             # noqa: E402

BEFORE_THE_PLAN = datetime.date(2026, 11, 1)


class HungryGapsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="garden-gaps-")
        self.data = os.path.join(self.folder, "data")
        code, out, err = run("--data-dir", self.data, "-y", "-q", "data", "import-ods", ODS)
        self.assertEqual(code, 0, out + err)

    def tearDown(self):
        shutil.rmtree(self.folder)

    def budget_gap_weeks(self):
        connection = db.connect(self.data, readonly=True)
        try:
            results = model.calculate_from_inputs(plan_inputs.read_inputs(connection))
        finally:
            connection.close()
        return results.budget["summary"]["weeks_with_no_food_harvest"]

    def gap_runs(self, today, **options):
        """The runs with nothing to eat (lean runs are tested on their own)."""
        runs, _, _ = plant_gaps.gaps_for_garden(self.data, today, **options)
        return [run_ for run_ in runs if run_.kind == "gap"]

    def test_lean_weeks_are_below_half_the_average_week(self):
        runs, average, _ = plant_gaps.gaps_for_garden(self.data, BEFORE_THE_PLAN)
        lean = [run_ for run_ in runs if run_.kind == "lean"]
        self.assertTrue(lean)
        self.assertAlmostEqual(average, 3.7, places=1)
        self.assertEqual((lean[0].first_week, lean[0].weeks), (datetime.date(2027, 3, 1), 2))
        self.assertGreater(lean[0].pounds_short, 0)
        self.assertEqual([run_.first_week for run_ in runs], sorted(run_.first_week for run_ in runs))

        gaps_only, _, _ = plant_gaps.gaps_for_garden(self.data, BEFORE_THE_PLAN, lean_share=0)
        self.assertEqual({run_.kind for run_ in gaps_only}, {"gap"}, "--lean-below 0: gaps only")

    def test_a_stated_need_is_the_lean_line(self):
        """#98 decision 7: with a weekly need of 15 lb, a 14 lb week is lean; the share of the average is not used."""
        runs, average, need = plant_gaps.gaps_for_garden(self.data, BEFORE_THE_PLAN, need_lb_per_week=15)
        self.assertEqual(need, 15)
        line = gaps.lean_line([], need_lb_per_week=15)
        self.assertEqual(line, 15)
        lean_weeks = sum(run_.weeks for run_ in runs if run_.kind == "lean")
        default_runs, _, _ = plant_gaps.gaps_for_garden(self.data, BEFORE_THE_PLAN)
        self.assertGreater(lean_weeks, sum(run_.weeks for run_ in default_runs if run_.kind == "lean"),
                           "15 lb a week is far above half this plan's 3.7 lb average week")
        candidate = next(candidate for run_ in runs for candidate in run_.candidates)
        self.assertIsNotNone(candidate.amount_for_target, "the need is the default target for bags")

    def test_garden_init_records_the_need(self):
        garden = os.path.join(self.folder, "fed-household")
        code, out, err = run("init", garden, "--year", "2027", "--need-lb-per-week", "15", "--non-interactive",
                             "--no-default", "--no-link")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(plant_gaps.configured_need(os.path.join(garden, "data")), 15)

    def test_act_soon_lists_dates_within_eight_weeks_soonest_first(self):
        runs, _, _ = plant_gaps.gaps_for_garden(self.data, BEFORE_THE_PLAN)
        soon = gaps.act_soon(runs)
        self.assertTrue(soon)
        days = [candidate.days_to_act for _, candidate in soon]
        self.assertEqual(days, sorted(days))
        self.assertTrue(all(0 <= day <= gaps.ACT_SOON_DAYS for day in days))

    def test_runs_are_the_budget_gap_weeks(self):
        runs = self.gap_runs(BEFORE_THE_PLAN)
        self.assertEqual(sum(gap.weeks for gap in runs), self.budget_gap_weeks())
        self.assertEqual((runs[0].first_week, runs[0].weeks), (datetime.date(2026, 11, 30), 13))

    def test_candidates_are_disabled_food_plantings_in_harvest_during_the_gap(self):
        gap = self.gap_runs(BEFORE_THE_PLAN, target_lb_per_week=2)[0]
        names = [(candidate.variety, candidate.planting_number) for candidate in gap.candidates]
        self.assertIn(("Arugula (variety TBD)", 1), names)
        for candidate in gap.candidates:
            self.assertGreater(candidate.pounds_per_unit_in_gap, 0)
            self.assertLessEqual(candidate.first_harvest_date, gap.last_day)
            self.assertGreaterEqual(candidate.amount_for_target, 1)
        self.assertEqual(len(gap.uncovered_weeks), 12, "most of the winter gap has no candidate at all")

    def test_enabling_a_candidate_takes_its_covered_weeks_off_the_budget(self):
        gap = self.gap_runs(BEFORE_THE_PLAN)[0]
        arugula = next(candidate for candidate in gap.candidates if candidate.gap_weeks_covered)
        before = self.budget_gap_weeks()

        connection = db.connect(self.data)
        try:
            plant_bags.set_bags(connection, arugula.planting_id, 1, arugula.planting_number)
        finally:
            connection.close()

        self.assertEqual(self.budget_gap_weeks(), before - arugula.gap_weeks_covered)

    def test_a_date_that_has_passed_is_next_years(self):
        gap = self.gap_runs(datetime.date(2026, 12, 8))[0]
        first_arugula = next(candidate for candidate in gap.candidates
                             if candidate.variety == "Arugula (variety TBD)" and candidate.planting_number == 1)
        self.assertTrue(first_arugula.too_late)
        self.assertFalse(gap.candidates[0].too_late, "candidates still possible this year come first")

    def test_bags_set_both_rows_of_a_pair(self):
        connection = db.connect(self.data)
        try:
            pair_id = connection.execute(
                "SELECT planting_id FROM plantings WHERE row_type = 'start indoors' LIMIT 1").fetchone()[0]
            number = connection.execute("SELECT MIN(planting_number) FROM plantings WHERE planting_id = ?",
                                        (pair_id,)).fetchone()[0]
            plant_bags.set_bags(connection, pair_id, 3, number)
            bags = {row_type: value for row_type, value in connection.execute(
                "SELECT row_type, bags_to_plant FROM plantings WHERE planting_id = ? AND planting_number = ?",
                (pair_id, number))}
        finally:
            connection.close()
        self.assertEqual(set(bags.values()), {3})
        self.assertEqual(len(bags), 2, "start indoors and transplant")

    def test_runs_and_ranges(self):
        mondays = [datetime.date(2027, 1, 4), datetime.date(2027, 1, 11), datetime.date(2027, 2, 1)]
        self.assertEqual([(run_.first_week, run_.weeks) for run_ in gaps.gap_runs(mondays)],
                         [(datetime.date(2027, 1, 4), 2), (datetime.date(2027, 2, 1), 1)])
        self.assertEqual(gaps.week_ranges(mondays), "2027-01-04 to 2027-01-11, 2027-02-01")
        self.assertEqual(gaps.amount_for(2, 0.32), 7)
        self.assertIsNone(gaps.amount_for(None, 0.32))

    def test_a_candidate_is_sized_in_its_own_unit(self):
        """#7: a bed planting's pounds are per square foot, not per bag; a blank unit is still a bag."""
        calculated = {"plants_per_bag": 4, "est_yield_lb_per_plant": 0.5, "spacing_in": 6,
                      "first_harvest_date": datetime.date(2027, 5, 1), "harvest_window_end": datetime.date(2027, 5, 28)}
        in_a_bag = {"bags_to_plant": 0, "unit": ""}
        in_a_bed = {"bags_to_plant": 0, "unit": "sq_ft"}

        self.assertEqual(gaps.one_unit_pounds(in_a_bag, calculated), 2.0)      # 4 plants x 0.5 lb
        self.assertEqual(gaps.one_unit_pounds(in_a_bed, calculated), 2.0)      # 144 / 6^2 = 4 plants x 0.5 lb
        in_a_bed_wider = dict(in_a_bed)
        self.assertEqual(gaps.one_unit_pounds(in_a_bed_wider, dict(calculated, spacing_in=12)), 0.5)   # 1 plant
        self.assertEqual(gaps.one_unit_pounds({"bags_to_plant": 0, "unit": "plants"}, calculated), 0.5)
        self.assertEqual(plant_gaps.amount_text(12, "sq_ft"), "12 sq ft")
        self.assertEqual(plant_gaps.amount_text(3, "bag"), "3 bag(s)")

    def test_commands(self):
        code, out, err = run("--data-dir", self.data, "plant", "gaps", "--date", "2026-11-01",
                             "--target-lb-per-week", "2")
        self.assertEqual(code, 0, err)
        self.assertIn("Hungry gaps: 13 week(s) with no enabled food crop in harvest; 27 lean week(s)", out)
        self.assertIn("garden plant bags 'arugula|NOW26|0|direct' 7 --number 1", out)
        code, out, err = run("--data-dir", self.data, "plant", "bags", "nothing|here", "1", "-y")
        self.assertNotEqual(code, 0)
        self.assertIn("No planting", err)


if __name__ == "__main__":
    unittest.main()
