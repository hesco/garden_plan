"""#482: the desktop window's keys (Ctrl-Q, Ctrl-S, Ctrl-Shift-S, Ctrl-P), and the Plan page naming its garden. Ctrl-Shift-S is Save As (@hesco, in chat, 2026-12-21 15:52)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, report_window, webview, window_gardens  # noqa: E402


class ShortcutsAndHeadingTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-482-")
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

    def test_the_plan_heading_names_the_garden_with_a_link_to_choose_another(self):
        page = webview.render("/", self.window)[1]

        self.assertIn("<h1 id='page-title'>Plan — Sample: spring</h1>", page)
        self.assertIn("<p id='choose-garden'><a href='/gardens'>Choose another garden</a></p>", page)

    def test_every_page_lists_the_keys_and_listens_for_them(self):
        page = webview.render("/shop", self.window)[1]

        self.assertIn("Ctrl-S save · Ctrl-Shift-S save as · Ctrl-P print the report · Ctrl-Q quit", page)
        self.assertIn("event.ctrlKey || event.metaKey", page)

    def test_ctrl_s_keeps_a_snapshot_and_says_when_nothing_changed(self):
        status, saved = self.call("POST", "/history/save", {})
        status_again, again = self.call("POST", "/history/save", {})

        self.assertEqual(200, status)
        self.assertTrue(saved["id"])
        self.assertEqual("saved from the window", saved["subject"])
        self.assertIsNone(again["id"])

    def test_ctrl_s_with_nothing_changed_keeps_no_snapshot_though_a_typed_note_always_does(self):
        self.call("POST", "/history/save", {})

        unchanged = self.call("POST", "/history/save", {})[1]
        noted = self.call("POST", "/history/save", {"note": "before the frost"})[1]

        self.assertEqual((None, "Nothing to save"), (unchanged["id"], unchanged["subject"][:15]))
        self.assertEqual("before the frost", noted["subject"])

    def test_ctrl_shift_s_saves_the_garden_and_its_plan_under_a_free_name(self):
        planting = next(row for row in self.call("GET", "/plantings", query={"enabled": "1"})[1]
                        if row["start_method"] == "direct")
        self.call("PATCH", "/plantings/%s/bags" % planting["planting_id"], {"bags": 7})

        status, taken = self.call("GET", "/gardens/name", query={"name": "Sample: spring"})
        status_saved, saved = self.call("POST", "/gardens/save-as", {"name": "backyard"})
        copy = [row for row in self.call("GET", "/plantings")[1] if row["planting_id"] == planting["planting_id"]]
        copied_without_history = not os.path.exists(os.path.join(saved["data"], "local", "history.git"))
        status_again, refused = self.call("POST", "/gardens/save-as", {"name": "backyard"})

        self.assertEqual((False, "Sample: spring 2"), (taken["free"], taken["suggestion"]))
        self.assertEqual((200, "backyard", "Sample: spring"), (status_saved, saved["name"], saved["copied_from"]))
        self.assertEqual(self.window.data_folder, saved["data"])
        self.assertEqual({7.0}, {float(row["bags_to_plant"]) for row in copy})
        self.assertTrue(copied_without_history)
        self.assertEqual(400, status_again)
        self.assertIn("backyard 2", refused["error"])

    def test_ctrl_p_prints_the_report_read_here_with_the_system_dialog(self):
        page = webview.render(webview.REPORT_READ_PATH, self.window)[1]

        self.assertIn("get('print') === '1'", page)
        self.assertIn("window.print()", page)

    def test_ctrl_q_in_a_browser_says_garden_serve_keeps_running(self):
        status, page = webview.render(webview.QUIT_PATH, self.window)

        self.assertEqual(200, status)
        self.assertIn("garden is still running", page)

    def test_the_desktop_window_quits_on_its_own_path(self):
        main_rs = os.path.join(ROOT, "desktop", "src-tauri", "src", "main.rs")
        with open(main_rs, encoding="utf-8") as source:
            code = source.read()

        self.assertIn('const QUIT_PATH: &str = "%s";' % webview.QUIT_PATH, code)
        self.assertIn(".plugin(quit_when_asked())", code)


if __name__ == "__main__":
    unittest.main()
