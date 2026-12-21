"""#356: undo and the report from the window. The History page and its routes; the Report page, the report read in
the window without Chromium, and the routes that make the PDF and open it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, report_window, webview, window_gardens  # noqa: E402
from garden.db import GardenError  # noqa: E402


class ReportInTheWindowTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.TemporaryDirectory(prefix="garden-356-")
        environment = {"HOME": cls.home.name, "XDG_CONFIG_HOME": os.path.join(cls.home.name, ".config"),
                       "USERPROFILE": cls.home.name}
        cls.patcher = mock.patch.dict(os.environ, environment)
        cls.patcher.start()
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        cls.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(cls.window, "spring")

    @classmethod
    def tearDownClass(cls):
        cls.patcher.stop()
        cls.home.cleanup()

    def call(self, method, path, body=None):
        return api.handle(method, "/api/v1" + path, self.window.data_folder, {}, body, window=self.window)

    def test_the_report_page_offers_the_pdf_and_reading_it_here(self):
        status, page = webview.render("/report", self.window)

        self.assertEqual(200, status)
        self.assertIn("Make the PDF", page)
        self.assertIn("href='/report/read'", page)
        self.assertIn('href="/report">Report</a>', page)

    def test_the_report_reads_in_the_window_with_its_charts_and_a_print_button(self):
        with mock.patch("garden.report.render.Printer", side_effect=AssertionError("no Chromium for reading")):
            status, page = webview.render(webview.REPORT_READ_PATH, self.window)

        self.assertEqual(200, status)
        self.assertIn("<svg", page)
        self.assertIn("window.print()", page)
        self.assertIn("Back to the garden", page)

    def test_without_chromium_the_pdf_route_is_a_400_saying_how_to_install_it(self):
        missing = GardenError("the report needs Playwright: pip install playwright && playwright install chromium")

        with mock.patch("garden.report.build", side_effect=missing):
            status, answer = self.call("POST", "/report", {})

        self.assertEqual(400, status)
        self.assertIn("playwright install chromium", answer["error"])

    def test_the_pdf_route_returns_its_path_and_the_newest_is_listed(self):
        made = {"pdf": os.path.join(report_window.report_folder(self.window.data_folder), "plan.pdf"), "pages": 9,
                "sections": [("Budget", 3, 2)]}

        with mock.patch("garden.report.build", return_value=made):
            status, answer = self.call("POST", "/report", {})

        self.assertEqual(200, status)
        self.assertEqual((made["pdf"], 9), (answer["pdf"], answer["pages"]))
        self.assertEqual([{"title": "Budget", "first_page": 3, "pages": 2}], answer["sections"])

    def test_opening_before_any_pdf_is_made_says_to_make_it_first(self):
        with mock.patch.object(report_window, "latest_pdf", return_value=None):
            status, answer = self.call("POST", "/report/open", {})

        self.assertEqual(400, status)
        self.assertIn("make it first", answer["error"])

    def test_history_saves_lists_newest_first_and_restores_only_with_confirm(self):
        first = self.call("POST", "/history", {"note": "before more bags"})[1]
        planting_id = self.call("GET", "/plantings")[1][0]["planting_id"]
        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": 4})
        self.call("POST", "/history", {"note": "four bags"})

        listed = self.call("GET", "/history")[1]
        refused = self.call("POST", "/history/%s/restore" % first["id"][:8], {})
        status, restored = self.call("POST", "/history/%s/restore" % first["id"][:8], {"confirm": True})
        status_page, page = webview.render("/history", self.window)

        self.assertEqual(["four bags", "before more bags"], [entry["subject"] for entry in listed[:2]])
        self.assertEqual(400, refused[0])
        self.assertEqual((200, first["id"]), (status, restored["restored"]["id"]))
        self.assertIn("Keep a snapshot now", page)
        self.assertIn("restoreSnapshot(", page)

    def test_each_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        self.assertIn("post", description["paths"]["/api/v1/report"])
        self.assertIn("get", description["paths"]["/api/v1/report"])
        self.assertIn("post", description["paths"]["/api/v1/report/open"])
        self.assertIn("get", description["paths"]["/api/v1/history"])
        self.assertIn("post", description["paths"]["/api/v1/history"])
        self.assertIn("post", description["paths"]["/api/v1/history/{id}/restore"])


if __name__ == "__main__":
    unittest.main()
