"""#169: garden/model/daylight.py, day length from latitude, against published sunrise-to-sunset times. Stdlib only."""
import datetime
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden.model import daylight                       # noqa: E402
from garden.report import content                       # noqa: E402

ATLANTA_LATITUDE = 33.749
THREE_MINUTES = 3 / 60


def hours(hours_part, minutes, seconds=0):
    return hours_part + minutes / 60 + seconds / 3600


class DayLengthTest(unittest.TestCase):
    def test_atlanta_winter_solstice(self):
        # Published: 9 h 54 m 32 s on Dec 21, 2024 (11Alive, from sunrise 7:38 to sunset 5:33)
        measured = daylight.day_length_hours(ATLANTA_LATITUDE, datetime.date(2024, 12, 21))
        self.assertAlmostEqual(measured, hours(9, 54, 32), delta=THREE_MINUTES)

    def test_atlanta_a_month_after(self):
        # Published: 10 h 17 m 35 s on Jan 21, 2026 (timeanddate.com)
        measured = daylight.day_length_hours(ATLANTA_LATITUDE, datetime.date(2026, 1, 21))
        self.assertAlmostEqual(measured, hours(10, 17, 35), delta=THREE_MINUTES)

    def test_atlanta_summer_is_4_h_29_m_longer(self):
        winter = daylight.day_length_hours(ATLANTA_LATITUDE, datetime.date(2026, 12, 21))
        summer = daylight.day_length_hours(ATLANTA_LATITUDE, datetime.date(2026, 6, 21))
        self.assertAlmostEqual(summer - winter, hours(4, 29), delta=THREE_MINUTES)

    def test_equator_is_about_twelve_hours_all_year(self):
        for month in (3, 6, 9, 12):
            self.assertAlmostEqual(daylight.day_length_hours(0, datetime.date(2027, month, 21)), 12.1, delta=0.1)

    def test_southern_hemisphere_is_the_mirror(self):
        southern_june = daylight.day_length_hours(-33.75, datetime.date(2027, 6, 21))
        northern_december = daylight.day_length_hours(33.75, datetime.date(2027, 12, 21))
        self.assertAlmostEqual(southern_june, northern_december, delta=THREE_MINUTES)

    def test_polar_day_and_night_stay_in_range(self):
        self.assertEqual(daylight.day_length_hours(80, datetime.date(2027, 6, 21)), 24)
        self.assertEqual(daylight.day_length_hours(80, datetime.date(2027, 12, 21)), 0)

    def test_every_day_of_a_span(self):
        span = daylight.day_lengths(45, datetime.date(2027, 1, 1), datetime.date(2027, 1, 31))
        self.assertEqual(len(span), 31)
        self.assertEqual(span[0][0], datetime.date(2027, 1, 1))
        self.assertLess(span[0][1], span[-1][1], "January days lengthen")

    def test_hours_and_minutes(self):
        self.assertEqual(daylight.hours_and_minutes(9.909), "9 h 55 m")
        self.assertEqual(daylight.hours_and_minutes(14.0), "14 h 00 m")


class ReportWordingTest(unittest.TestCase):
    def test_estimates_say_where_they_were_made(self):
        self.assertEqual(content.estimate_origin("8b"), "generalized zone 8b estimates")
        self.assertIn("not yet checked for zone 4b", content.estimate_origin("4b"))

    def test_frost_labels(self):
        self.assertEqual(content.frost_label("LSF27"), "last spring frost")
        self.assertEqual(content.frost_label("FFF27"), "first fall frost")
        self.assertEqual(content.frost_label("NOW26"), "")

    def test_short_days_each_winter(self):
        self.assertIn("Dec 10 to Jan 4 each winter", content.short_days_text(33.5, 2026))
        self.assertIn("Nov 6 to Feb 6 each winter", content.short_days_text(45, 2026))
        self.assertIn("Jun 8 to Jul 6 each winter", content.short_days_text(-33.5, 2026))
        self.assertIn("never drop below 10 hours", content.short_days_text(26, 2026))

    def test_short_day_runs_join_consecutive_days(self):
        days = [(datetime.date(2026, 12, day), hours) for day, hours in ((1, 10.2), (2, 9.9), (3, 9.8), (4, 10.1), (5, 9.9))]
        self.assertEqual(content.short_day_runs(days), [(datetime.date(2026, 12, 2), datetime.date(2026, 12, 3)),
                                                        (datetime.date(2026, 12, 5), datetime.date(2026, 12, 5))])

    def test_latitude_text(self):
        self.assertEqual(content.latitude_text(33.5), "33.5° N")
        self.assertEqual(content.latitude_text(-33.5), "33.5° S")


if __name__ == "__main__":
    unittest.main()
