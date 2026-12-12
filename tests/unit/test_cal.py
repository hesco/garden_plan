"""#14 (garden cal): the plan's planting actions as an .ics calendar."""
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
from garden import cli, calendar_ics, db                        # noqa: E402
from test_data import run, ODS                             # noqa: E402


class CalendarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-cal-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        connection = db.connect(cls.data, readonly=True)
        # The fixture's fall plantings stand through winter; the soil-temperature reminder (#180) is tested apart.
        cls.events = calendar_ics.calendar_events(connection, harvest="with", soil_temperature=False)
        cls.actions_only = calendar_ics.calendar_events(connection, soil_temperature=False)   # harvests off by default
        cls.harvests_only = calendar_ics.calendar_events(connection, harvest="only")
        cls.with_reminders = calendar_ics.calendar_events(connection)
        cls.enabled = connection.execute("SELECT COUNT(*) FROM plantings WHERE COALESCE(bags_to_plant, 0) > 0 "
                                         "AND COALESCE(status, '') <> 'done'").fetchone()[0]
        connection.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_plantings_standing_through_winter_add_the_weekly_soil_temperature_reminder(self):
        reminders = [event for event in self.with_reminders if event.action == calendar_ics.SOIL_TEMPERATURE]
        self.assertGreater(len(reminders), 0)
        self.assertEqual(len(self.with_reminders), len(self.actions_only) + len(reminders))
        self.assertTrue(all(event.day.weekday() == 0 for event in reminders), "each on a Monday")

    def test_one_action_per_enabled_planting_and_harvest_starts(self):
        self.assertEqual(len(self.actions_only), self.enabled)
        harvests = [event for event in self.events if event.summary.startswith("Harvest begins")]
        self.assertEqual(len(self.events), len(self.actions_only) + len(harvests))
        self.assertEqual(self.harvests_only, harvests, "--harvest-only: for whoever preserves the food")
        self.assertEqual(self.events, sorted(self.events, key=lambda event: (event.day, event.summary)))

    def test_uids_are_stable_and_unique(self):
        self.assertEqual(len({event.uid for event in self.events}), len(self.events))
        self.assertEqual(len({event.uid for event in self.with_reminders}), len(self.with_reminders))
        connection = db.connect(self.data, readonly=True)
        again = calendar_ics.calendar_events(connection, harvest="with", soil_temperature=False)
        reminders_again = calendar_ics.calendar_events(connection)
        connection.close()
        self.assertEqual([event.uid for event in again], [event.uid for event in self.events])
        self.assertEqual([event.uid for event in reminders_again], [event.uid for event in self.with_reminders])

    def test_ics_format(self):
        stamp = datetime.datetime(2026, 12, 7, 22, 0, tzinfo=datetime.timezone.utc)
        text = calendar_ics.ics_text(self.events, "garden plan 2027", stamp)
        lines = text.split("\r\n")
        self.assertEqual((lines[0], lines[-2], lines[-1]), ("BEGIN:VCALENDAR", "END:VCALENDAR", ""))
        self.assertEqual(text.count("BEGIN:VEVENT"), len(self.events))
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in lines), "folded at 75 octets")
        self.assertNotIn("\n", text.replace("\r\n", ""), "CRLF only")

    def test_escaping_and_folding(self):
        self.assertEqual(calendar_ics.escape("a;b,c\nd\\"), "a\\;b\\,c\\nd\\\\")
        long_line = "DESCRIPTION:" + "Kale — starts " * 10
        folded = calendar_ics.fold(long_line)
        self.assertTrue(all(len(part.encode("utf-8")) <= 75 for part in folded.split("\r\n")))
        self.assertEqual(folded.replace("\r\n ", ""), long_line)

    def test_from_date_and_command(self):
        code, out, error = run("--data-dir", self.data, "cal", "--from", "2027-06-01", "-o",
                               os.path.join(self.folder, "plan.ics"))
        self.assertEqual(code, 0, out + error)
        with open(os.path.join(self.folder, "plan.ics"), encoding="utf-8", newline="") as calendar_file:
            starts = [line for line in calendar_file.read().split("\r\n") if line.startswith("DTSTART")]
        self.assertTrue(starts and all(line[-8:] >= "20270531" for line in starts), "weeks start on Monday 05-31")

    def test_one_event_per_week_names_what_to_do(self):
        """The default (#85, the maintainer): one reminder a week, not one per task."""
        weeks = calendar_ics.weekly_events(self.actions_only, "garden plan 2027")
        self.assertLess(len(weeks), len(self.actions_only))
        self.assertTrue(all(week.day.weekday() == 0 and week.reminder for week in weeks), "Mondays, with a reminder")
        self.assertEqual(sum(week.description.count("\n  ") for week in weeks), len(self.actions_only),
                         "every task is listed once, with its own date")
        busy = next(week for week in weeks if week.day == datetime.date(2027, 2, 22))
        self.assertIn("sow French sorrel, Mustard greens, Sea kale", busy.summary)
        self.assertIn("Sat 2027-02-27: Basil (variety TBD)", busy.description)
        again = calendar_ics.weekly_events(self.actions_only, "garden plan 2027")
        self.assertEqual([week.uid for week in again], [week.uid for week in weeks], "re-importing updates")
        text = calendar_ics.ics_text(weeks, "garden plan 2027")
        self.assertEqual(text.count("BEGIN:VALARM"), len(weeks))
        self.assertIn("TRIGGER;RELATED=START:PT8H", text)

    def test_each_and_the_harvest_options(self):
        each = os.path.join(self.folder, "each.ics")
        # --no-soil-temperature: this counts #14's planting tasks; the reminder (#180) is counted in test_soil_temperature
        code, out, error = run("--data-dir", self.data, "cal", "--no-soil-temperature", "--each", "-o", each)
        self.assertEqual(code, 0, out + error)
        with open(each, encoding="utf-8", newline="") as calendar_file:
            self.assertEqual(calendar_file.read().count("BEGIN:VEVENT"), len(self.actions_only))
        code, out, error = run("--data-dir", self.data, "cal", "--with-harvest", "--harvest-only")
        self.assertEqual(code, cli.USAGE, "one or the other")


if __name__ == "__main__":
    unittest.main()
