"""#491: the Plan page shows where today falls, greys the past (logged, recorded, or not logged yet), and logs a past
step in a pop-over."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, db, plant_list, webview, window_gardens  # noqa: E402

LATER = "2027-03-01"


class PlanTodayTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-491-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "spring")

    def tearDown(self):
        self.home.cleanup()

    def table(self, today):
        connection = db.connect(self.window.data_folder)
        try:
            plantings = webview.by_action_date(plant_list.list_plantings(connection, enabled=True, dates=True))
            logged = webview.logged_steps(connection)
        finally:
            connection.close()
        return plantings, webview.progress_table(plantings, logged, today)

    def states(self, html):
        return re.findall(r"<tr class='step-([a-z-]+)' data-planting-id='([^']*)' data-row-type='([^']*)'", html)

    def test_a_today_line_falls_between_the_past_and_the_future(self):
        plantings, html = self.table(LATER)
        order = re.findall(r"<tr (?:id='today-line'|class='step-([a-z-]+)')", html)

        line = order.index("")
        self.assertTrue(all(state != "future" for state in order[:line]))
        self.assertTrue(all(state == "future" for state in order[line + 1:]))
        self.assertIn("Today, Monday 1 March 2027", html)

    def test_a_past_step_not_logged_stands_out_with_log_it(self):
        plantings, html = self.table(LATER)

        self.assertIn("not-logged", [state for state, _, _ in self.states(html)])
        self.assertIn("<span class='unlogged'>not logged yet</span>", html)
        self.assertIn("onclick='openLogStep(this)'>Log it…</button>", html)

    def test_a_logged_step_is_greyed_and_struck_through_with_its_date(self):
        direct = next(planting for planting in self.table(LATER)[0] if planting["row_type"] == "direct sow")
        api.handle("POST", "/api/v1/journal", self.window.data_folder, {},
                   {"entry_type": "direct-sow", "happened_on": direct["action_date"],
                    "values": {"planting": direct["planting_id"], "variety": direct["species_variety"].split(" — ")[0]}},
                   window=self.window)

        html = self.table(LATER)[1]

        self.assertIn(("logged", direct["planting_id"], "direct sow"), self.states(html))
        self.assertIn("<s>%s</s><span class='step-note done-note'>✓ logged %s</span>"
                      % (direct["action_date"], direct["action_date"]), html)

    def test_progress_saved_on_the_row_without_a_journal_entry_counts_as_recorded(self):
        planting = next(planting for planting in self.table(LATER)[0] if planting["row_type"] == "direct sow")
        api.handle("PATCH", "/api/v1/plantings/" + planting["planting_id"], self.window.data_folder, {},
                   {"status": "direct-sown", "row_type": "direct sow", "planting_number": planting["planting_number"],
                    "date": planting["action_date"]}, window=self.window)

        self.assertIn(("recorded", planting["planting_id"], "direct sow"), self.states(self.table(LATER)[1]))

    def test_future_steps_look_as_they_did(self):
        plantings, html = self.table("2026-01-01")

        self.assertEqual({"future"}, {state for state, _, _ in self.states(html)})
        self.assertNotIn("Log it…</button>", html)

    def test_the_page_has_the_pop_over_and_keeps_its_checkboxes(self):
        page = webview.render("/", self.window)[1]

        self.assertIn("<dialog id='log-step'>", page)
        self.assertIn('const STEP_ENTRY = {"start indoors": "seed-start", "direct sow": "direct-sow", '
                      '"transplant": "plant-out"};', page)
        self.assertIn("class='pick'", page)
        self.assertIn("id='today-line'", page)


if __name__ == "__main__":
    unittest.main()
