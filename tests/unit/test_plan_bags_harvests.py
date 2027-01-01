"""#554: whole bags shown as whole numbers, whatever set them; one Harvests column, start over end, centered
(@hesco, in chat, 2026-12-24 15:01)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, db, textio, webview, window_gardens  # noqa: E402


class PlanBagsAndHarvestsTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-554-")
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

    def call(self, method, path, body=None, query=None):
        return api.handle(method, "/api/v1" + path, self.window.data_folder, query or {}, body, window=self.window)

    def bags_of(self, planting_id):
        plantings = self.call("GET", "/plan")[1]["plantings"]
        return [row["bags_to_plant"] for row in plantings if row["planting_id"] == planting_id]

    def test_whole_if_whole(self):
        self.assertEqual([7, 2.5, None, "x"], [textio.whole_if_whole(value) for value in (7.0, 2.5, None, "x")])

    def test_bags_set_through_the_api_are_stored_whole(self):
        planting_id = self.call("GET", "/plantings")[1][0]["planting_id"]

        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 7.0})
        stored = self.bags_of(planting_id)

        self.assertTrue(stored)
        self.assertTrue(all(value == 7 and isinstance(value, int) for value in stored), stored)

    def test_bags_set_on_many_at_once_are_stored_whole(self):
        planting_id = self.call("GET", "/plantings")[1][0]["planting_id"]

        status, _ = self.call("POST", "/plantings/bags", {"plantings": [{"planting_id": planting_id, "bags": 3.0}]})
        stored = self.bags_of(planting_id)

        self.assertEqual(200, status)
        self.assertTrue(stored and all(value == 3 and isinstance(value, int) for value in stored), stored)

    def test_half_a_bag_is_turned_away_plainly(self):
        planting_id = self.call("GET", "/plantings")[1][0]["planting_id"]

        status, answer = self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 1.5})

        self.assertEqual(400, status)
        self.assertIn("bags are whole: 1 or 2", answer["error"])

    def test_every_bags_field_takes_whole_numbers_only(self):
        page = webview.render("/", self.window.data_folder)[1]
        weeks = webview.render("/weeks", self.window.data_folder)[1]

        self.assertEqual("type='number' min='0' step='1' inputmode='numeric'", webview.BAGS_FIELD)
        self.assertIn("<input id='bags' " + webview.BAGS_FIELD, page)
        self.assertIn("<input class='gap-bags' " + webview.BAGS_FIELD, weeks)
        self.assertNotIn("step='0.5'", page.replace("id='hunger-threshold' type='number' min='0' step='0.5'", ""))
        self.assertNotIn("step='0.5'", weeks.replace("id='hunger-threshold' type='number' min='0' step='0.5'", ""))
        self.assertIn('field.step = "1";', webview.SCRIPT)
        self.assertNotIn('step = "0.5"', webview.SCRIPT)

    def test_progress_is_the_state_over_the_date_and_save_and_dates_stay_on_one_line(self):
        page = webview.render("/", self.window.data_folder)[1]

        self.assertIn("<td class='progress'><select>", page)
        self.assertIn("</select><br><span class='progress-when'><input type='date'", page)
        self.assertRegex(page, r"<td class='date'>\d{4}-\d\d-\d\d</td>")
        self.assertIn("td.date, .progress-when { white-space: nowrap; }", webview.STYLE)

    def statuses_of(self, planting_id):
        connection = db.connect(self.window.data_folder, readonly=True)
        try:
            return sorted({row[0] for row in connection.execute(
                "SELECT status FROM plantings WHERE planting_id = ?", (planting_id,))})
        finally:
            connection.close()

    def test_bags_added_make_a_planting_planned_and_none_make_it_new_again(self):
        planting_id = "bokchoy|NOW26|0|direct"

        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 3})
        with_bags = self.statuses_of(planting_id)
        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 0})
        without = self.statuses_of(planting_id)

        self.assertEqual((["planned"], ["new"]), (with_bags, without))

    def test_a_planting_further_along_keeps_its_status(self):
        planting_id = "bokchoy|NOW26|0|direct"
        connection = db.connect(self.window.data_folder)
        with connection:
            connection.execute("UPDATE plantings SET status = 'seeded' WHERE planting_id = ?", (planting_id,))
        connection.close()

        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 0})
        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 2})

        self.assertEqual(["seeded"], self.statuses_of(planting_id))

    def test_empty_date_fields_get_today_on_this_computer_s_calendar_not_utc(self):
        page = webview.render("/", self.window.data_folder)[1]
        start = webview.SCRIPT.index("function localToday() {")
        script = webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

        self.assertIn("if (!field.value) field.value = localToday();", page)
        self.assertNotIn("valueAsDate", page)
        self.assertIn("now.getFullYear()", script)
        self.assertIn("now.getMonth() + 1", script)
        self.assertIn("now.getDate()", script)

    def test_a_plan_already_holding_7_0_shows_7(self):
        planting = {"species_variety": "Bok choy", "row_type": "direct sow", "bags_to_plant": 7.0,
                    "action_date": "2026-12-24", "in_bag_date": "2026-12-24", "first_harvest_date": "2027-03-23",
                    "harvest_window_end": "2027-04-13", "planting_id": "bokchoy|NOW26|0|direct",
                    "planting_number": 1, "status": "new", "planted_date_actual": None}

        table = webview.progress_table([planting])

        self.assertIn("<td>7</td>", table)
        self.assertNotIn("7.0", table)

    def test_one_harvests_column_start_over_end_centered(self):
        page = webview.render("/", self.window.data_folder)[1]

        self.assertIn("<th class='harvests'>Harvests</th>", page)
        self.assertNotIn("First harvest", page)
        self.assertNotIn("Harvest ends", page)
        self.assertRegex(page, r"<td class='harvests'>\d{4}-\d\d-\d\d<br>\d{4}-\d\d-\d\d</td>")
        self.assertIn("td.harvests, th.harvests { text-align: center;", webview.STYLE)


if __name__ == "__main__":
    unittest.main()
