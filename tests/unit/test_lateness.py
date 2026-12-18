"""#289: how late a planting is, and what garden says about it."""
import datetime
import unittest

from garden import lateness

TODAY = datetime.date(2026, 12, 18)


def planting(row_type="direct sow", status="new", planted=None, planting_id="spinach|FFF26|-45|direct", bags=1):
    return {"planting_id": planting_id, "row_type": row_type, "status": status, "planted_date_actual": planted,
            "species_variety": "Spinach (variety TBD) — seed", "bags_to_plant": bags}


def calculated(action_date, days_to_harvest=45, **dates):
    return dict({"variety": "Spinach (variety TBD)", "action_date": action_date, "days_to_harvest": days_to_harvest},
                **dates)


class GradeTest(unittest.TestCase):

    def test_red_at_a_third_of_the_days_to_harvest(self):
        self.assertIsNone(lateness.grade_for(0, 45))
        self.assertEqual(lateness.grade_for(1, 45), lateness.LATE)
        self.assertEqual(lateness.grade_for(14, 45), lateness.LATE)
        self.assertEqual(lateness.grade_for(15, 45), lateness.VERY_LATE)

    def test_no_days_to_harvest_is_late_not_red(self):
        self.assertEqual(lateness.grade_for(200, 0), lateness.LATE)

    def test_the_label_reads_without_colour(self):
        late = lateness.Lateness("Spinach", "id", "direct sow", TODAY, 1, 45, lateness.LATE)
        self.assertEqual(late.label(), "late 1 day")
        late.days_late, late.grade = 20, lateness.VERY_LATE
        self.assertEqual(late.label(), "very late 20 days")


class PlantingLatenessTest(unittest.TestCase):

    def test_a_planting_not_yet_done_whose_date_has_passed(self):
        late = lateness.planting_lateness(planting(), calculated(datetime.date(2026, 12, 8)), TODAY)

        self.assertEqual((late.days_late, late.grade), (10, lateness.LATE))
        self.assertEqual(late.next_window, datetime.date(2027, 12, 8))
        self.assertIsNone(late.next_planting_id)

    def test_on_time_or_ahead_is_not_late(self):
        self.assertIsNone(lateness.planting_lateness(planting(), calculated(TODAY), TODAY))
        self.assertIsNone(lateness.planting_lateness(planting(), calculated(datetime.date(2027, 1, 5)), TODAY))

    def test_done_plantings_never_warn(self):
        long_ago = calculated(datetime.date(2026, 9, 1))
        for status in ("seeded", "transplanted", "direct-sown", "harvesting", "done"):
            self.assertIsNone(lateness.planting_lateness(planting(status=status), long_ago, TODAY), status)
        self.assertIsNone(lateness.planting_lateness(planting(planted="2026-09-02"), long_ago, TODAY))

    def test_a_missed_indoor_sowing_is_late_not_red(self):
        """Starts bought for the transplant date rescue it: the transplant row is the one that turns red."""
        row = planting(row_type="start indoors", planting_id="kale|LSF27|-21|transplant")
        dates = calculated(datetime.date(2026, 9, 1), start_indoors_date=datetime.date(2026, 9, 1))
        late = lateness.planting_lateness(row, dates, TODAY)

        self.assertEqual(late.grade, lateness.LATE)
        self.assertIn("buy starts", lateness.advice(late)[0])

    def test_the_transplant_row_is_judged_by_its_transplant_date(self):
        row = planting(row_type="transplant", planting_id="kale|LSF27|-21|transplant")
        dates = calculated("2026-11-01", transplant_date="2026-12-15")
        late = lateness.planting_lateness(row, dates, TODAY)

        self.assertEqual((late.due_date, late.days_late), (datetime.date(2026, 12, 15), 3))

    def test_the_next_window_is_another_planting_still_ahead(self):
        next_dates = {"Spinach (variety TBD)": [(datetime.date(2027, 2, 1), "spinach|LSF27|-60|direct"),
                                               (datetime.date(2026, 12, 8), "spinach|FFF26|-45|direct")]}
        late = lateness.planting_lateness(planting(), calculated(datetime.date(2026, 12, 8)), TODAY, next_dates)

        self.assertEqual((late.next_window, late.next_planting_id), (datetime.date(2027, 2, 1), "spinach|LSF27|-60|direct"))
        self.assertIn("its next window, 2027-02-01 (spinach|LSF27|-60|direct)", lateness.advice(late)[1])


class PlanLatenessTest(unittest.TestCase):

    def test_enabled_plantings_in_plan_order_with_dates_from_the_cache(self):
        plantings = [planting(bags=0), planting(planting_id="b"), planting(planting_id="c")]
        rows = [calculated("2026-11-01"), calculated("2026-11-01"), calculated("2027-03-01")]

        late = lateness.plan_lateness(plantings, rows, TODAY)

        self.assertEqual([found.planting_id for found in late], ["b"])
        self.assertEqual(late[0].next_window, datetime.date(2027, 3, 1))

    def test_advice_and_summary(self):
        red = lateness.Lateness("Spinach", "id", "direct sow", TODAY, 30, 45, lateness.VERY_LATE,
                                datetime.date(2027, 9, 7))
        late = lateness.Lateness("Kale", "id2", "transplant", TODAY, 3, 55, lateness.LATE, datetime.date(2027, 3, 27))

        self.assertIn("a third or more of its 45 days to harvest", lateness.advice(red)[0])
        self.assertTrue(lateness.advice(red)[1].startswith("Plant now only under cover"))
        self.assertTrue(lateness.advice(late)[1].startswith("Plant now and accept a shorter harvest"))
        self.assertEqual(lateness.summary([]), "")
        self.assertTrue(lateness.summary([red, late]).startswith("2 planting steps past their date (1 very late)"))

    def test_the_caveat_names_its_sources(self):
        caveat = " ".join(lateness.caveat_lines())
        for source in ("https://ucanr.edu/node/115929", "https://smallfarms.cornell.edu/", "docs/ag_science/winter.md"):
            self.assertIn(source, caveat)


if __name__ == "__main__":
    unittest.main()
