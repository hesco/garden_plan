"""#356 and #475: undo, the report and the calendar from the window. The History page and its routes; the Report page, the report read in
the window without Chromium, and the routes that make the PDF and open it."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, db, report_window, webview, window_gardens  # noqa: E402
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

        self.assertEqual("four bags", listed[0]["subject"])
        self.assertIn("bags_to_plant", listed[1]["subject"])
        self.assertEqual("before more bags", listed[2]["subject"])
        self.assertEqual(400, refused[0])
        self.assertEqual((200, first["id"]), (status, restored["restored"]["id"]))
        self.assertIn("Keep a snapshot now", page)
        self.assertIn("restoreSnapshot(", page)

    def test_the_calendar_is_written_as_garden_cal_writes_it_and_opened_in_the_calendar_app(self):
        status, made = self.call("POST", "/calendar", {"harvest": "with"})
        with open(made["path"], encoding="utf-8") as calendar_file:
            text = calendar_file.read()
        with mock.patch.object(report_window.subprocess, "Popen") as opener, \
                mock.patch.object(report_window, "installed_default_app", return_value=True), \
                mock.patch.object(report_window.sys, "platform", "linux"):
            opener.return_value.wait.return_value = 0
            opened = self.call("POST", "/calendar/open", {})
        status_page, page = webview.render("/report", self.window)

        self.assertEqual(200, status)
        self.assertTrue(made["path"].endswith(".ics"))
        self.assertGreater(made["events"], 0)
        self.assertTrue(text.startswith("BEGIN:VCALENDAR"))
        self.assertEqual((200, made["path"]), (opened[0], opened[1]["opened"]))
        self.assertEqual(["xdg-open", made["path"]], opener.call_args[0][0])
        self.assertIn("Make the calendar", page)

    def test_making_the_calendar_opens_nothing_and_offers_its_folder_and_the_app(self):
        with mock.patch.object(report_window.subprocess, "Popen") as opener, \
                mock.patch.object(report_window.sys, "platform", "linux"):
            opener.return_value.wait.return_value = 0
            status, made = self.call("POST", "/calendar", {})
            opened_by_making = opener.call_count
            status_folder, shown = self.call("POST", "/calendar/folder", {})
        page = webview.render("/report", self.window)[1]

        self.assertEqual(0, opened_by_making)
        self.assertEqual((200, os.path.dirname(made["path"])), (status_folder, shown["opened"]))
        self.assertEqual(["xdg-open", os.path.dirname(made["path"])], opener.call_args[0][0])
        self.assertIn("Show the folder", page)
        self.assertIn("Open in my calendar app", page)

    def test_a_calendar_harvest_other_than_no_with_or_only_is_a_400(self):
        status, answer = self.call("POST", "/calendar", {"harvest": "sometimes"})

        self.assertEqual(400, status)

    def test_a_change_made_in_the_window_is_a_snapshot_history_lists_and_restore_undoes(self):
        planting_id = self.call("GET", "/plantings")[1][0]["planting_id"]
        bags_before = self.bags_of(planting_id)
        self.call("PATCH", "/plantings/%s/bags" % planting_id, {"bags": bags_before + 3})
        listed = self.call("GET", "/history")[1]

        status, restored = self.call("POST", "/history/%s/restore" % listed[1]["id"][:8], {"confirm": True})

        self.assertIn("bags_to_plant", listed[0]["subject"])
        self.assertEqual(200, status)
        self.assertEqual(bags_before, self.bags_of(planting_id))

    def test_a_note_keeps_a_snapshot_even_when_nothing_changed(self):
        self.call("POST", "/history", {"note": "first mark"})
        kept = self.call("POST", "/history", {"note": "second mark"})[1]
        unnoted = self.call("POST", "/history", {})[1]

        self.assertEqual("second mark", kept["subject"])
        self.assertIsNone(unnoted["id"])

    def test_restoring_the_plan_as_it_is_says_so_where_it_can_be_seen(self):
        start = webview.SCRIPT.index("function restoreSnapshot(")
        restore_script = webview.SCRIPT[start:webview.SCRIPT.index("/* ---- the guided tour", start)]

        self.assertIn("if (outcome.now)", restore_script)
        self.assertIn("Nothing to restore: the plan is already as", restore_script)
        self.assertIn('getElementById("history-result").scrollIntoView', restore_script)

    def bags_of(self, planting_id):
        plantings = self.call("GET", "/plan")[1]["plantings"]
        return [row["bags_to_plant"] for row in plantings if row["planting_id"] == planting_id][0]

    def test_restore_asks_on_the_page_and_both_buttons_show_they_are_working(self):
        start = webview.SCRIPT.index("function keepSnapshot(button) {")
        history_script = webview.SCRIPT[start:webview.SCRIPT.index("/* ---- the guided tour", start)]

        self.assertNotIn("confirm(", history_script.replace("confirm: true", ""))
        self.assertIn('yes.textContent = "Yes, restore";', history_script)
        self.assertIn('working(yes, "Restoring…")', history_script)
        self.assertIn('working(button, "Keeping…")', history_script)

    def test_a_pdf_older_than_the_plan_says_so_and_a_new_one_does_not(self):
        folder = report_window.report_folder(self.window.data_folder)
        os.makedirs(folder, exist_ok=True)
        pdf = os.path.join(folder, "garden_plan_2027_report.pdf")
        with open(pdf, "wb") as pdf_file:
            pdf_file.write(b"%PDF-1.4")
        database = db.db_path(self.window.data_folder)

        os.utime(pdf, (1000, 1000))
        status_old, older = self.call("GET", "/report")
        page_old = webview.render("/report", self.window)[1]
        os.utime(pdf, (os.path.getmtime(database) + 60,) * 2)
        status_new, newer = self.call("GET", "/report")
        page_new = webview.render("/report", self.window)[1]
        os.remove(pdf)

        self.assertEqual((True, False), (older["stale"], newer["stale"]))
        self.assertIn("Open the older PDF", page_old)
        self.assertIn("Open the PDF", page_new)
        self.assertNotIn("older than your plan", page_new)

    def test_the_report_read_here_is_centered_in_a_page_width_column(self):
        status, page = webview.render(webview.REPORT_READ_PATH, self.window)

        self.assertIn("<div class='read-here'>", page)
        self.assertIn("max-width: 8.5in; margin: 1.2rem auto", page)

    def test_each_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        self.assertIn("post", description["paths"]["/api/v1/report"])
        self.assertIn("get", description["paths"]["/api/v1/report"])
        self.assertIn("post", description["paths"]["/api/v1/report/open"])
        self.assertIn("get", description["paths"]["/api/v1/history"])
        self.assertIn("post", description["paths"]["/api/v1/history"])
        self.assertIn("post", description["paths"]["/api/v1/history/{id}/restore"])
        self.assertIn("post", description["paths"]["/api/v1/calendar"])
        self.assertIn("post", description["paths"]["/api/v1/calendar/open"])
        self.assertIn("post", description["paths"]["/api/v1/calendar/folder"])



class SystemChromiumTest(unittest.TestCase):
    """Without Playwright, the PDF prints with a Chromium the computer has (@hesco, in chat, 2026-12-21 14:35)."""

    def test_garden_chromium_names_one_by_hand(self):
        from garden.report import render

        self.assertEqual(sys.executable, render.system_chromium({"GARDEN_CHROMIUM": sys.executable}, "linux"))

    def test_windows_finds_edge_where_it_installs_itself(self):
        from garden.report import render

        with tempfile.TemporaryDirectory() as program_files:
            edge = os.path.join(program_files, "Microsoft", "Edge", "Application", "msedge.exe")
            os.makedirs(os.path.dirname(edge))
            open(edge, "w").close()

            with mock.patch("shutil.which", return_value=None):
                found = render.system_chromium({"ProgramFiles(x86)": program_files}, "win32")

        self.assertEqual(edge, found)

    def test_with_neither_the_message_names_both_ways_out(self):
        from garden.report import render

        with mock.patch.object(render.Printer, "start_playwright", return_value="the report needs Playwright"), \
                mock.patch.object(render, "system_chromium", return_value=None):
            with self.assertRaises(GardenError) as raised:
                with render.Printer(tempfile.gettempdir()):
                    pass

        self.assertIn("sudo apt install chromium", str(raised.exception))
        self.assertIn("Microsoft Edge", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
