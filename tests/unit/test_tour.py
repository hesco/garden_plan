"""#459: the guided tour. Every step points at something on its own page, the words are in one file, the menu can
start it again, and a first run's new garden starts it by itself."""
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import tour, webview, window_gardens  # noqa: E402


class TourTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-459-")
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

    def test_every_step_points_at_something_on_its_page(self):
        window_gardens.start_from_sample(self.window, "four-season")

        for step in tour.STEPS:
            status, page = webview.render(step["page"], self.window)

            self.assertEqual(200, status, step["page"])
            if step["target"]:
                self.assertIn("id='%s'" % step["target"], page.replace('"', "'"), step["title"])

    def test_each_step_is_a_sentence_or_two(self):
        for step in tour.STEPS:
            sentences = re.findall(r"[.!?](?:\s|$)", step["text"])

            self.assertLessEqual(len(sentences), 3, step["title"])

    def test_every_page_carries_the_tour_and_the_menu_starts_it(self):
        window_gardens.start_from_sample(self.window, "four-season")

        status, page = webview.render("/shop", self.window)

        self.assertIn('href="/?tour=0">Take the tour</a>', page)
        self.assertIn("const TOUR = ", page)
        self.assertIn(tour.STEPS[0]["title"], page)

    def test_a_first_run_starts_the_tour_and_a_later_visit_does_not(self):
        status, first_page = webview.render("/gardens", self.window)
        window_gardens.start_from_sample(self.window, "four-season")
        status, later_page = webview.render("/gardens", self.window)

        self.assertIn("data-first-run='1'", first_page)
        self.assertIn("data-first-run='0'", later_page)
        self.assertIn('firstRun() ? "/?tour=0" : "/"', first_page)


if __name__ == "__main__":
    unittest.main()
