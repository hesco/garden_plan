"""#504: Log… on every row of the Plan page, for anything that happened to that planting or variety."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from garden import api, journal, journal_window, webview, window_gardens  # noqa: E402


class LogAnyEntryTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-504-")
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)

        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "perennial-only")

    def page(self):
        return webview.render("/", self.window)[1]

    def test_every_row_has_log(self):
        page = self.page()
        rows = re.findall(r"<tr class='step-[a-z-]+' data-planting-id=.*?</tr>", page)

        self.assertTrue(rows)
        for row in rows:
            self.assertRegex(row, r"onclick='openLog\(this\)'>Log(…| it…)</button>")

    def test_rows_carry_their_codes_for_the_pop_over(self):
        page = self.page()

        self.assertIn("data-planting-id='sunchoke|NOW26|0|tuber'", page)
        self.assertRegex(page, r"data-planting-id='sunchoke\|NOW26\|0\|tuber'[^>]*data-planting-code='s\d{4}' "
                               r"data-variety-code='s\d{4}'")

    def test_only_kinds_that_name_a_planting_or_a_variety_are_offered(self):
        offered = {name for group in journal_window.entry_groups(for_a_planting=True) for name in group["kinds"]}
        status, groups = api.handle("GET", "/api/v1/journal/groups", None, {"for": "planting"})

        self.assertEqual(set(), offered & {"air-temp", "rain", "sun", "soil-test"})
        self.assertIn("pest", offered)
        self.assertIn("harvest", offered)
        self.assertEqual((200, journal_window.entry_groups(for_a_planting=True)), (status, groups))
        for name in offered:
            details = {detail.name for detail in journal.ENTRY_TYPES[name].details}
            self.assertTrue(details & {"planting", "variety"}, name)

    def test_the_pop_over_opens_on_the_waiting_step_else_on_harvest_and_fills_in_the_ids(self):
        page = self.page()

        self.assertIn('const kindWanted = stepWaiting ? loggingRow.dataset.entryType : "harvest";', page)
        self.assertIn('if (names.includes("planting")) values.planting = loggingRow.dataset.plantingId;', page)
        self.assertIn('if (names.includes("variety")) values.variety = loggingRow.dataset.variety;', page)
        self.assertIn("<select id='log-group' onchange='logGroupChosen()'>", page)

    def test_a_care_entry_from_a_logged_row_goes_against_the_planting_and_leaves_the_row(self):
        planting = "sunchoke|NOW26|0|tuber"
        api.handle("POST", "/api/v1/journal", self.window.data_folder, {},
                   {"entry_type": "plant-out", "values": {"planting": planting}}, window=self.window)
        before = re.search(r"<tr class='(step-[a-z-]+)' data-planting-id='%s'" % re.escape(planting), self.page()).group(1)

        status, entry = api.handle("POST", "/api/v1/journal", self.window.data_folder, {},
                                   {"entry_type": "pest", "values": {"planting": planting,
                                                                     "note": "sprayed off the aphids"}},
                                   window=self.window)
        after = re.search(r"<tr class='(step-[a-z-]+)' data-planting-id='%s'" % re.escape(planting), self.page()).group(1)

        self.assertEqual(200, status)
        self.assertIn(planting, str(entry))
        self.assertEqual(("step-logged", "step-logged"), (before, after))


if __name__ == "__main__":
    unittest.main()
