"""#479: the Plan page's checked rows: resize them, disable them in the plan, or remove them from it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, webview, window_gardens  # noqa: E402


class PlantBulkTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-479-")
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
        return api.handle(method, "/api/v1" + path, self.window.data_folder, query, body, window=self.window)

    def plantings(self):
        return self.call("GET", "/plantings")[1]

    def pick(self, count, start_method=None):
        chosen = []
        for row in self.plantings():
            key = {"planting_id": row["planting_id"], "planting_number": row["planting_number"]}
            if float(row["bags_to_plant"] or 0) > 0 and key not in chosen and \
                    (start_method is None or row["start_method"] == start_method):
                chosen.append(key)
        return chosen[:count]

    def rows_of(self, chosen):
        keys = {(planting["planting_id"], planting["planting_number"]) for planting in chosen}
        return [row for row in self.plantings() if (row["planting_id"], row["planting_number"]) in keys]

    def test_resize_sets_the_bags_on_every_checked_planting_both_rows_of_a_pair_together(self):
        chosen = self.pick(2, "transplant")

        status, done = self.call("POST", "/plantings/bulk", {"action": "resize", "plantings": chosen, "bags": 4})

        self.assertEqual((200, 2, 4.0), (status, done["plantings"], done["bags"]))
        rows = self.rows_of(chosen)
        self.assertGreater(len(rows), 2)
        self.assertEqual({4.0}, {float(row["bags_to_plant"]) for row in rows})

    def test_disable_sets_zero_bags_and_keeps_the_rows(self):
        chosen = self.pick(1)

        self.call("POST", "/plantings/bulk", {"action": "disable", "plantings": chosen})

        rows = self.rows_of(chosen)
        self.assertTrue(rows)
        self.assertEqual({0.0}, {float(row["bags_to_plant"] or 0) for row in rows})

    def test_remove_takes_the_rows_out_keeps_a_snapshot_and_the_finder_still_finds_the_crop(self):
        chosen = self.pick(1, "direct")
        variety = self.rows_of(chosen)[0]["species_variety"].split(" — ")[0]

        status, done = self.call("POST", "/plantings/bulk", {"action": "remove", "plantings": chosen})
        history = self.call("GET", "/history")[1]
        found = self.call("GET", "/find", query={"q": variety.split(" (")[0]})[1]

        self.assertEqual([], self.rows_of(chosen))
        self.assertTrue(done["snapshot"])
        # The removal is the newest snapshot (a change made in the window is kept as it happens, #356); the one
        # bulk remove keeps first is just under it.
        self.assertIn("removed", history[0]["subject"])
        self.assertEqual("before removing 1 planting(s) from the plan", history[1]["subject"])
        self.assertTrue(any(match.get("variety") == variety or match["name"] == variety for match in found))

    def test_nothing_checked_or_no_bags_to_resize_to_is_said_plainly(self):
        status_none, none = self.call("POST", "/plantings/bulk", {"action": "disable", "plantings": []})
        status_zero, zero = self.call("POST", "/plantings/bulk",
                                      {"action": "resize", "plantings": self.pick(1), "bags": 0})

        self.assertEqual((400, 400), (status_none, status_zero))
        self.assertIn("check at least one", none["error"])
        self.assertIn("Disable in plan sets 0", zero["error"])

    def test_the_plan_page_has_checkboxes_and_the_action_bar_in_place_of_the_disable_buttons(self):
        page = webview.render("/", self.window)[1]

        self.assertIn("<input type='checkbox' id='pick-all'", page)
        self.assertIn("class='pick'", page)
        for action in ("Resize to … bags", "Disable in plan", "Remove from plan"):
            self.assertIn(action, page)
        self.assertIn("<button id='bulk-apply' onclick='bulkApply()' disabled>Apply</button>", page)
        self.assertNotIn("Disable a variety", page)
        self.assertIn("noticeAfterReload(done.snapshot ? snapshotNotice(done.snapshot", page)
        self.assertIn('link: {href: "/history", text: "See History"}', page)

    def test_disabled_rows_stay_on_the_plan_page_folded_under_the_table_and_can_be_checked(self):
        chosen = self.pick(1)
        self.call("POST", "/plantings/bulk", {"action": "disable", "plantings": chosen})

        page = webview.render("/", self.window)[1]
        table, folded = page.split("<details id='plan-disabled'", 1)
        row = "data-planting-id='%s'" % webview.escape(chosen[0]["planting_id"])

        self.assertNotIn(row, table.split("<table id='plan-table'", 1)[-1])
        self.assertIn(row, folded.split("</details>", 1)[0])
        self.assertIn("disabled in the plan (0 bags)", folded)
        self.assertIn('"#plan-table .pick:checked, #plan-disabled .pick:checked"', page)

    def test_every_row_disabled_still_shows_them_with_the_action_bar(self):
        self.call("POST", "/plantings/bulk", {"action": "disable", "plantings": self.pick(100)})

        page = webview.render("/", self.window)[1]

        self.assertIn("Nothing enabled yet.", page)
        self.assertIn("<div id='bulk-bar'", page)
        self.assertIn("<details id='plan-disabled'", page)

    def test_the_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        self.assertIn("post", description["paths"]["/api/v1/plantings/bulk"])


if __name__ == "__main__":
    unittest.main()
