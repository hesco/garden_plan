"""#480: the window's Journal, Glossary and Feedback pages, the routes behind them, and their steps in the tour."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, feedback, glossary, journal_window, tour, webview, window_gardens  # noqa: E402


class JournalGlossaryFeedbackTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory(prefix="garden-480-")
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

    def test_the_journal_records_any_type_and_lists_the_newest_first(self):
        status, kinds = self.call("GET", "/journal/types")
        status_pest, pest = self.call("POST", "/journal", {"entry_type": "pest",
                                                           "values": {"product": "aphids; soap spray"}})
        status_buy, bought = self.call("POST", "/journal", {"entry_type": "purchase",
                                                            "values": {"item": "Napoli carrot seed", "cost": "7.15"}})
        status_list, latest = self.call("GET", "/journal", query={"limit": "2"})
        page = webview.render("/journal", self.window)[1]

        self.assertIn("purchase", [kind["name"] for kind in kinds])
        self.assertEqual((200, 200), (status_pest, status_buy))
        self.assertEqual([bought["id"], pest["id"]], [entry["id"] for entry in latest])
        self.assertIn("Napoli carrot seed", page)
        self.assertIn("id='journal-form'", page)

    def test_a_missing_detail_is_a_warning_not_a_refusal(self):
        status, entry = self.call("POST", "/journal", {"entry_type": "harvest", "values": {}})

        self.assertEqual(200, status)
        self.assertTrue(entry["warnings"])

    def test_the_window_shows_no_command_line_words(self):
        for kind in journal_window.entry_types():
            for text in [kind["help"]] + [detail["ask"] for detail in kind["details"]]:
                self.assertNotIn("`", text, kind["name"])
                self.assertNotIn("--", text, kind["name"])

    def test_the_glossary_explains_the_words_the_window_uses(self):
        page = webview.render("/glossary", self.window)[1]
        terms = [term for term, _ in glossary.TERMS]

        for word in ("Succession planting", "Direct sow", "Planting window", "Hungry weeks", "Estimate"):
            self.assertIn(word, terms)
            self.assertIn(word, page)

    def test_the_glossary_is_in_alphabetical_order(self):
        terms = [term for term, _ in glossary.TERMS]

        self.assertEqual(sorted(terms, key=str.lower), terms)

    def test_feedback_opens_only_its_own_addresses_in_the_browser(self):
        opened = []

        address = feedback.open_option("bug", opener=opened.append)
        status, refused = self.call("POST", "/feedback/open", {"option": "https://example.invalid/"})
        page = webview.render("/feedback", self.window)[1]

        self.assertEqual([address], opened)
        self.assertIn("2_something_broke.yml", address)
        self.assertEqual(400, status)
        for _, question, action, _ in feedback.OPTIONS:
            self.assertIn(action, page.replace("&#x27;", "'"))

    def test_the_tour_has_twelve_steps_with_the_journal_glossary_and_feedback_after_the_report(self):
        pages = [step["page"] for step in tour.STEPS]

        self.assertEqual(12, len(pages))
        self.assertEqual(["/report", "/journal", "/glossary", "/feedback"], pages[7:11])

    def test_each_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        for path, method in (("/api/v1/journal/types", "get"), ("/api/v1/journal", "get"),
                             ("/api/v1/journal", "post"), ("/api/v1/feedback/open", "post")):
            self.assertIn(method, description["paths"][path])



class TestimonialLinkTest(unittest.TestCase):
    def test_the_feedback_page_links_to_the_testimonial_form(self):
        from garden import feedback, webview

        opened = []
        address = feedback.open_option("testimonial", opener=opened.append)

        self.assertEqual(opened, [feedback.REPOSITORY + "/issues/new?template=5_testimonial.yml"])
        self.assertEqual(address, opened[0])
        self.assertIn("Share your testimonial for garden-plan", webview.feedback_page(None))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", "5_testimonial.yml")))

if __name__ == "__main__":
    unittest.main()
