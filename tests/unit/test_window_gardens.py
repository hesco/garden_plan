"""#352: the window's gardens: a first run opens on the Gardens page, starts from a sample or makes a garden, and
opens one from the list; the API routes behind it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, webview, window_gardens  # noqa: E402


class FirstRunTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-352-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        self.window = window_gardens.WindowGarden(None)

    def tearDown(self):
        self.home.cleanup()

    def call(self, method, path, body=None, query=None):
        return api.handle(method, "/api/v1" + path, self.window.data_folder, query, body, window=self.window)

    def test_with_no_garden_every_page_is_the_gardens_page(self):
        status, page = webview.render("/shop", self.window)

        self.assertEqual(200, status)
        self.assertIn("<title>Welcome to garden-plan", page)
        self.assertIn("Start from a sample garden", page)
        self.assertIn("<select id='sample-kind' onchange='describeSample()'>", page)
        self.assertIn("<option value='four-season' data-purpose='something to harvest in every season of the plan "
                      "year' selected>four-season</option>", page)
        self.assertNotIn("<button onclick='startSample(&quot;spring&quot;)'>", page)
        self.assertIn("Make your own garden", page)

    def test_a_route_that_needs_a_garden_says_where_to_make_one(self):
        status, answer = self.call("GET", "/plantings")

        self.assertEqual(400, status)
        self.assertIn("Gardens page", answer["error"])

    def test_the_samples_are_offered_with_what_each_is_for(self):
        status, offered = self.call("GET", "/gardens/samples")

        self.assertEqual(200, status)
        self.assertEqual(["spring", "summer", "fall", "winter", "four-season", "perennial-only"],
                         [sample["kind"] for sample in offered])
        self.assertTrue(all(sample["purpose"] for sample in offered))

    def test_starting_from_a_sample_shows_it_and_never_makes_it_the_default(self):
        status, made = self.call("POST", "/gardens/sample", {"kind": "four-season"})

        self.assertEqual(200, status, made)
        self.assertEqual("Sample: four-season", made["name"])
        self.assertGreater(made["plantings"], 0)
        self.assertEqual(os.path.join(made["folder"], "data"), self.window.data_folder)

        listed = {garden["display_name"]: garden for garden in self.call("GET", "/gardens")[1]}
        self.assertTrue(listed["Sample: four-season"]["shown"])
        self.assertFalse(listed["Sample: four-season"]["default"])

        status, plantings = self.call("GET", "/plantings", query={"enabled": "1"})
        self.assertEqual(200, status)
        self.assertTrue(plantings)

    def test_making_your_own_garden_makes_it_the_default_and_shows_it(self):
        status, made = self.call("POST", "/gardens", {"answers": {"plan.year": "2027"}})

        self.assertEqual(200, status, made)
        self.assertEqual("My garden", made["name"])
        listed = {garden["display_name"]: garden for garden in self.call("GET", "/gardens")[1]}
        self.assertTrue(listed["My garden"]["default"])
        self.assertTrue(listed["My garden"]["shown"])

        status, again = self.call("POST", "/gardens", {})
        self.assertEqual(400, status)
        self.assertIn("already a garden", again["error"])

    def test_opening_a_garden_shows_it_and_makes_it_the_default_only_when_asked(self):
        self.call("POST", "/gardens", {})
        self.call("POST", "/gardens/sample", {"kind": "perennial-only"})
        sample = next(garden for garden in self.call("GET", "/gardens")[1] if garden["display_name"].startswith("Sample"))

        status, opened = self.call("POST", "/gardens/my_garden/open", {})
        self.assertEqual(200, status, opened)
        self.assertEqual(os.path.dirname(self.window.data_folder), opened["folder"])
        self.assertFalse(sample["default"])

        status, opened = self.call("POST", "/gardens/%s/open" % sample["name"], {"default": True})
        self.assertEqual(200, status, opened)
        defaults = [garden["display_name"] for garden in self.call("GET", "/gardens")[1] if garden["default"]]
        self.assertEqual([sample["display_name"]], defaults)

    def test_questions_come_with_their_suggested_defaults(self):
        status, asked = self.call("GET", "/gardens/questions")

        self.assertEqual(200, status)
        keys = [question["key"] for question in asked]
        self.assertIn("site.postal_code", keys)
        self.assertIn("site.last_spring_frost", keys)
        self.assertTrue(all("default" in question for question in asked))

    def test_every_gardens_route_is_described_in_openapi(self):
        status, described = self.call("GET", "/openapi.json")

        self.assertEqual(200, status)
        for path in ("/gardens", "/gardens/samples", "/gardens/questions", "/gardens/sample", "/gardens/{name}/open"):
            self.assertIn("/api/v1" + path, described["paths"], path)


if __name__ == "__main__":
    unittest.main()
