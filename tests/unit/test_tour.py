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

    def test_each_step_is_short_enough_to_read_on_its_panel(self):
        for step in tour.STEPS:
            self.assertLessEqual(len(step["text"].split()), 100, step["title"])

    def test_every_page_carries_the_tour_and_the_menu_starts_it(self):
        window_gardens.start_from_sample(self.window, "four-season")

        status, page = webview.render("/shop", self.window)

        self.assertIn('onclick="startTour(); return false;">Take the tour</a>', page)
        self.assertIn("const TOUR = ", page)
        self.assertIn(tour.STEPS[0]["title"], page)

    def test_a_first_run_starts_the_tour_and_a_later_visit_does_not(self):
        status, first_page = webview.render("/gardens", self.window)
        window_gardens.start_from_sample(self.window, "four-season")
        status, later_page = webview.render("/gardens", self.window)

        self.assertIn("data-first-run='1'", first_page)
        self.assertIn("data-first-run='0'", later_page)
        self.assertIn('if (firstRun()) startTour(); else window.location.href = "/";', first_page)



class TourOnASampleTest(unittest.TestCase):
    """The tour runs on a sample garden; your own is left as it is, and shown again after (@hesco, 2026-12-21 16:53)."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-459-sample-")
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

    def test_on_your_own_garden_the_tour_switches_to_a_sample_and_comes_back(self):
        window_gardens.make_own_garden(self.window, name="backyard")
        own = self.window.data_folder

        started = window_gardens.tour_start(self.window)
        on_sample = self.window.data_folder
        ended = window_gardens.tour_end(self.window, started["from"])

        self.assertEqual((True, "backyard", "Sample: four-season"), (started["switched"], started["from"], started["to"]))
        self.assertNotEqual(own, on_sample)
        self.assertEqual(("backyard", own), (ended["back_to"], self.window.data_folder))

    def test_on_a_sample_the_tour_stays_where_it_is(self):
        window_gardens.start_from_sample(self.window, "spring")
        shown = self.window.data_folder

        started = window_gardens.tour_start(self.window)

        self.assertEqual((False, "Sample: spring"), (started["switched"], started["to"]))
        self.assertEqual(shown, self.window.data_folder)

    def test_a_sample_you_already_have_is_used_rather_than_made_again(self):
        window_gardens.start_from_sample(self.window, "spring")
        window_gardens.make_own_garden(self.window, name="backyard")

        started = window_gardens.tour_start(self.window)

        self.assertEqual("Sample: spring", started["to"])


if __name__ == "__main__":
    unittest.main()


class TourButtonsAnswerAtOnceTest(unittest.TestCase):
    """#549: a tour button answers at once, and the tour moves one step however often it is clicked (rule 10;
    @hesco, in chat, 2026-12-24 14:26)."""

    def move_tour_script(self):
        start = webview.SCRIPT.index("function moveTour(clicked, buttons, next) {")
        return webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

    def test_every_tour_button_greys_out_so_the_tour_moves_one_step(self):
        self.assertIn('buttons.querySelectorAll("button").forEach(function (each) { each.disabled = true; });',
                      self.move_tour_script())

    def test_a_step_on_another_page_or_the_end_says_what_it_is_doing_with_the_seconds(self):
        script = self.move_tour_script()

        self.assertIn("working(clicked, TOUR.labels.opening)", script)
        self.assertIn("working(clicked, TOUR.labels.closing)", script)
        self.assertIn("TOUR.steps[next].page !== window.location.pathname", script)

    def test_the_words_are_with_the_tour_s_other_words(self):
        self.assertEqual(("Opening the page…", "Closing the tour…"), (tour.LABELS["opening"], tour.LABELS["closing"]))


class TourOfferTest(unittest.TestCase):
    """#546: a garden made before the window first opened is offered the tour once per computer, at the top of the
    page (@hesco, in chat, 2026-12-24 11:28: "(b)")."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-546-")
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

    def call(self, method, path, body=None):
        from garden import api
        return api.handle(method, "/api/v1" + path, self.window.data_folder, {}, body, window=self.window)

    def test_with_no_garden_there_is_no_offer_the_first_run_starts_the_tour(self):
        self.assertEqual((200, {"offer": False}), self.call("GET", "/tour/offer"))

    def test_a_garden_already_there_is_offered_the_tour_until_no_thanks(self):
        window_gardens.make_own_garden(self.window, name="backyard")

        before = self.call("GET", "/tour/offer")[1]["offer"]
        declined = self.call("POST", "/tour/offer", {})[1]["offer"]
        after = self.call("GET", "/tour/offer")[1]["offer"]

        self.assertEqual((True, False, False), (before, declined, after))

    def test_taking_the_tour_counts_as_the_answer(self):
        window_gardens.make_own_garden(self.window, name="backyard")

        window_gardens.tour_start(self.window)

        self.assertFalse(self.call("GET", "/tour/offer")[1]["offer"])

    def test_the_offer_is_one_line_at_the_top_with_take_the_tour_and_no_thanks_both_answered_at_once(self):
        start = webview.SCRIPT.index("async function offerTour() {")
        offer_script = webview.SCRIPT[start:webview.SCRIPT.index('window.addEventListener("load", offerTour);', start)]

        self.assertIn('document.getElementById("page-title").after(offer)', offer_script)
        self.assertIn('"Take the tour"', offer_script)
        self.assertIn('"No thanks"', offer_script)
        self.assertIn('working(take, "Opening the tour…")', offer_script)
        self.assertIn('working(decline, "Saving…")', offer_script)
