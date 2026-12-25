"""#353: find a crop or planting by a few letters or its code, best first; set a planting's bags from the window."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, codes, webview, window_gardens  # noqa: E402


class FindAndBagsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory(prefix="garden-353-")
        environment = {"HOME": cls.home.name, "XDG_CONFIG_HOME": os.path.join(cls.home.name, ".config"),
                       "USERPROFILE": cls.home.name}
        cls.patcher = mock.patch.dict(os.environ, environment)
        cls.patcher.start()
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        cls.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(cls.window, "four-season")

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()
        cls.home.cleanup()

    def call(self, method, path, body=None, query=None):
        return api.handle(method, "/api/v1" + path, self.window.data_folder, query, body, window=self.window)

    def kale_in_plan(self):
        status, found = self.call("GET", "/find", query={"q": "kale", "kind": "planting", "in_plan": "1"})
        self.assertEqual(200, status, found)
        return found[0]

    def test_a_few_letters_find_varieties_and_plantings_best_first(self):
        status, found = self.call("GET", "/find", query={"q": "kale", "limit": "5"})

        self.assertEqual(200, status, found)
        self.assertLessEqual(len(found), 5)
        in_plan = [match["in_plan"] for match in found]
        self.assertEqual(sorted(in_plan, reverse=True), in_plan)
        self.assertTrue(all("kale" in (match["name"] + " " + (match.get("variety") or "")).lower() for match in found))

    def test_adding_a_planting_already_in_the_plan_sets_its_bags_rather_than_nothing(self):
        planting = next(row for row in self.call("GET", "/plantings", query={"enabled": "1"})[1]
                        if row["start_method"] == "direct")
        variety = planting["species_variety"].split(" — ")[0]
        status, windows = self.call("GET", "/windows/%s" % variety)
        window = next(window_ for window_ in windows["windows"]
                      if (window_["anchor"], window_["start_method"]) == (planting["anchor"], "direct"))
        body = {"variety": variety, "window": window["anchor"],
                "start_method": window["start_method"], "bags": 4}

        status, preview = self.call("POST", "/plantings/enable", dict(body, confirm=False))
        status, done = self.call("POST", "/plantings/enable", dict(body, confirm=True))
        after = [row for row in self.call("GET", "/plantings")[1] if row["planting_id"] == planting["planting_id"]]
        status, again = self.call("POST", "/plantings/enable", dict(body, confirm=True))

        self.assertFalse(preview["applied"])
        self.assertTrue(preview["bags_set"])
        self.assertTrue(done["applied"])
        self.assertEqual({4.0}, {float(row["bags_to_plant"]) for row in after})
        self.assertEqual(([], False), (again["bags_set"], again["applied"]))

    def test_setting_bags_on_a_windows_planting_not_in_the_plan_adds_it(self):
        variety = "Summer squash (bush, variety TBD)"
        status, found = self.call("GET", "/find", query={"q": "summersquash|FFF27", "kind": "planting"})
        planting = next(match for match in found if match["name"] == "summersquash|FFF27|-95|direct")

        status, added = self.call("PATCH", "/plantings/%s/bags" % planting["code"],
                                  {"bags": 2, "variety": planting["variety"]})
        status_zero, zero = self.call("PATCH", "/plantings/summersquash|LSF27|70|direct/bags",
                                      {"bags": 0, "variety": variety})

        self.assertEqual(variety + " — seed", planting["variety"])
        self.assertEqual((200, True, 2.0), (status, added["added"], added["bags"]))
        self.assertTrue(added["rows"][0]["first_harvest_date"])
        self.assertEqual((200, []), (status_zero, zero["rows"]))

    def test_the_plan_page_runs_in_action_date_order(self):
        import re

        page = webview.render("/", self.window)[1]
        rows = re.findall(r"<tr data-planting-id='[^']*' data-row-type='[^']*' data-number='\d+'>.*?</tr>", page)
        action_dates = [re.findall(r"<td class='date'>([^<]*)</td>", row)[0] for row in rows]

        self.assertGreater(len(action_dates), 5)
        self.assertEqual(sorted(action_dates), action_dates)

    def test_a_row_with_no_action_date_comes_last(self):
        rows = [{"action_date": None, "species_variety": "a"}, {"action_date": "2027-03-01", "species_variety": "b"},
                {"action_date": "2027-01-15", "species_variety": "c"}]

        self.assertEqual(["c", "b", "a"], [row["species_variety"] for row in webview.by_action_date(rows)])

    def test_a_code_finds_its_own_planting_first(self):
        kale = self.kale_in_plan()

        status, found = self.call("GET", "/find", query={"q": kale["code"]})

        self.assertEqual(200, status)
        self.assertEqual(kale["code"], found[0]["code"])

    def test_setting_bags_by_code_changes_both_rows_and_returns_the_dates(self):
        kale = self.kale_in_plan()

        status, done = self.call("PATCH", "/plantings/%s/bags" % kale["code"], {"bags": 3})

        self.assertEqual(200, status, done)
        self.assertEqual(kale["name"], done["planting_id"])
        self.assertEqual({3.0}, {row["bags_to_plant"] for row in done["rows"]})
        self.assertTrue(any(row.get("first_harvest_date") for row in done["rows"]))

    def test_zero_disables_and_a_negative_number_is_refused(self):
        kale = self.kale_in_plan()

        status, done = self.call("PATCH", "/plantings/%s/bags" % kale["name"], {"bags": 0})
        self.assertEqual(200, status, done)
        self.assertEqual({0.0}, {row["bags_to_plant"] for row in done["rows"]})

        status, refused = self.call("PATCH", "/plantings/%s/bags" % kale["name"], {"bags": -1})
        self.assertEqual(400, status)
        self.assertIn("0 or more", refused["error"])

        self.call("PATCH", "/plantings/%s/bags" % kale["name"], {"bags": 1})

    def test_both_routes_are_described_in_openapi(self):
        status, described = self.call("GET", "/openapi.json")

        self.assertEqual(200, status)
        self.assertIn("/api/v1/find", described["paths"])
        self.assertIn("/api/v1/plantings/{planting_id}/bags", described["paths"])

    def test_the_plan_page_has_the_finder(self):
        status, page = webview.render("/", self.window)

        self.assertEqual(200, status)
        self.assertIn("id='find'", page)
        self.assertIn("function setBags", page)


class BestFirstTest(unittest.TestCase):

    def test_the_code_typed_then_what_is_in_the_plan_then_names_starting_so(self):
        found = [{"code": "s0002", "name": "Red kale", "in_plan": False},
                 {"code": "s0003", "name": "Kale 'Dwarf'", "in_plan": False},
                 {"code": "s0004", "name": "Kale (variety TBD)", "in_plan": True},
                 {"code": "s0005", "name": "Purple kale", "in_plan": False}]

        self.assertEqual(["s0004", "s0003", "s0002", "s0005"], [match["code"] for match in codes.best_first(found, "kale")])
        self.assertEqual("s0005", codes.best_first(found, "s5")[0]["code"])


if __name__ == "__main__":
    unittest.main()
