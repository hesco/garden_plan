"""#180: the weekly soil-temperature reminder's cold seasons (garden/calendar_ics.py). Stdlib only."""
import datetime
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import calendar_ics                          # noqa: E402

D = datetime.date
ANCHORS = {"NOW26": D(2026, 12, 10), "LSF27": D(2027, 3, 20), "FFF27": D(2027, 11, 15), "LSF28": D(2028, 3, 20)}


class ColdSeasonTest(unittest.TestCase):
    def test_from_each_first_fall_frost_to_the_next_last_spring_frost_within_the_plan(self):
        seasons = calendar_ics.cold_seasons(ANCHORS, D(2026, 12, 7), D(2028, 6, 18))
        self.assertEqual(seasons, [(D(2026, 12, 7), D(2027, 3, 20)), (D(2027, 11, 15), D(2028, 3, 20))])

    def test_a_plan_starting_in_summer_begins_its_first_season_at_the_frost(self):
        seasons = calendar_ics.cold_seasons(ANCHORS, D(2026, 7, 6), D(2027, 6, 30))
        self.assertEqual(seasons[0], (D(2026, 11, 15), D(2027, 3, 20)))

    def test_no_frost_anchors_no_seasons(self):
        self.assertEqual(calendar_ics.cold_seasons({"NOW26": D(2026, 12, 10)}, D(2026, 12, 7), D(2027, 6, 1)), [])

    def test_mondays_within_a_season(self):
        found = calendar_ics.mondays(D(2027, 11, 15), D(2027, 12, 1))
        self.assertEqual(found, [D(2027, 11, 15), D(2027, 11, 22), D(2027, 11, 29)])
        self.assertTrue(all(day.weekday() == 0 for day in calendar_ics.mondays(D(2027, 11, 17), D(2028, 1, 1))))

    def test_the_reminder_says_how_and_names_what_stands(self):
        event = calendar_ics.soil_temperature_event(D(2027, 11, 15), ["Kale (variety TBD)"])
        self.assertEqual(event.summary, "Measure soil temperature in bags and beds")
        self.assertIn("docs/soil_temp.md", event.description)
        self.assertIn("for Kale (variety TBD), in the ground now", event.description)


if __name__ == "__main__":
    unittest.main()
