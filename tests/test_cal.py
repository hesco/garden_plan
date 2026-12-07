"""#14 (garden cal): the plan's planting actions as an .ics calendar."""
import datetime
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
from garden import calendar_ics, db                        # noqa: E402
from test_data import run, ODS                             # noqa: E402


class CalendarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp(prefix="garden-cal-")
        cls.data = os.path.join(cls.folder, "data")
        code, _, error = run("--data-dir", cls.data, "data", "import-ods", ODS, "-y", "-q")
        assert code == 0, error
        connection = db.connect(cls.data, readonly=True)
        cls.events = calendar_ics.calendar_events(connection)
        cls.actions_only = calendar_ics.calendar_events(connection, include_harvest=False)
        cls.enabled = connection.execute("SELECT COUNT(*) FROM plantings WHERE COALESCE(bags_to_plant, 0) > 0 "
                                         "AND COALESCE(status, '') <> 'done'").fetchone()[0]
        connection.close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_one_action_per_enabled_planting_and_harvest_starts(self):
        self.assertEqual(len(self.actions_only), self.enabled)
        harvests = [event for event in self.events if event.summary.startswith("Harvest begins")]
        self.assertEqual(len(self.events), len(self.actions_only) + len(harvests))
        self.assertEqual(self.events, sorted(self.events, key=lambda event: (event.day, event.summary)))

    def test_uids_are_stable_and_unique(self):
        self.assertEqual(len({event.uid for event in self.events}), len(self.events))
        connection = db.connect(self.data, readonly=True)
        again = calendar_ics.calendar_events(connection)
        connection.close()
        self.assertEqual([event.uid for event in again], [event.uid for event in self.events])

    def test_ics_format(self):
        stamp = datetime.datetime(2026, 12, 7, 22, 0, tzinfo=datetime.timezone.utc)
        text = calendar_ics.ics_text(self.events, "garden plan 2027", stamp)
        lines = text.split("\r\n")
        self.assertEqual((lines[0], lines[-2], lines[-1]), ("BEGIN:VCALENDAR", "END:VCALENDAR", ""))
        self.assertEqual(text.count("BEGIN:VEVENT"), len(self.events))
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in lines), "folded at 75 octets")
        self.assertNotIn("\n", text.replace("\r\n", ""), "CRLF only")

    def test_escaping_and_folding(self):
        self.assertEqual(calendar_ics.escape("a;b,c\nd\\"), "a\;b\\,c\\nd\\\\")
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
        self.assertTrue(starts and all(line[-8:] >= "20270601" for line in starts))


if __name__ == "__main__":
    unittest.main()
