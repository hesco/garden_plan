"""#483: the desktop window's size and place, recorded on a clean close and offered back (never restored by itself)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, gardens, webview, window_geometry, window_gardens  # noqa: E402

LAST_TIME = {"x": 1930, "y": 40, "width": 1400, "height": 900, "maximized": False, "screen": "DP-1"}


class WindowGeometryTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-483-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        self.window = window_gardens.WindowGarden(None, desktop=True)

    def tearDown(self):
        self.home.cleanup()

    def call(self, method, path, body=None):
        return api.handle(method, "/api/v1" + path, None, {}, body, window=self.window)

    def test_nothing_is_offered_before_a_clean_close(self):
        status, offer = self.call("GET", "/window/geometry")

        self.assertEqual((200, None), (status, offer["recorded"]))

    def test_a_clean_close_records_it_and_the_next_start_offers_it(self):
        self.call("PUT", "/window/geometry", LAST_TIME)
        self.call("PUT", "/window/screens", {"screens": [{"name": "eDP-1"}, {"name": "DP-1"}]})

        status, offer = self.call("GET", "/window/geometry")

        self.assertEqual(1400, offer["recorded"]["width"])
        self.assertEqual("DP-1", offer["recorded"]["screen"])
        self.assertTrue(offer["screen_connected"])

    def test_a_screen_not_connected_now_is_said_so(self):
        self.call("PUT", "/window/geometry", LAST_TIME)
        self.call("PUT", "/window/screens", {"screens": [{"name": "eDP-1"}]})

        status, offer = self.call("GET", "/window/geometry")

        self.assertFalse(offer["screen_connected"])

    def test_it_is_kept_in_this_computers_settings_not_in_a_garden(self):
        window_geometry.record(LAST_TIME)

        from garden import gardens
        self.assertEqual(1930, gardens.user_settings()["window"]["x"])

    def test_a_window_too_small_or_without_numbers_is_refused(self):
        status, small = self.call("PUT", "/window/geometry", dict(LAST_TIME, width=50))
        status_bad, bad = self.call("PUT", "/window/geometry", dict(LAST_TIME, x="left"))

        self.assertEqual((400, 400), (status, status_bad))

    def test_only_the_desktop_windows_pages_offer_it(self):
        window_gardens.start_from_sample(self.window, "spring")
        in_window = webview.render("/shop", self.window)[1]
        in_browser = webview.render("/shop", window_gardens.WindowGarden(self.window.data_folder))[1]

        self.assertIn("<body data-desktop='1'>", in_window)
        self.assertNotIn("data-desktop", in_browser.split("<script>")[0])
        self.assertIn("id='window-geometry'", in_window)
        self.assertIn('if (document.body.dataset.desktop !== "1" || offeredThisSession()) return;', in_window)

    def test_the_last_size_and_place_can_be_named_and_offered_by_name(self):
        self.call("PUT", "/window/geometry", LAST_TIME)
        self.call("POST", "/window/profiles", {"name": "desk-home"})
        self.call("PUT", "/window/geometry", dict(LAST_TIME, x=0, y=0, width=1366, height=740, screen="eDP-1"))
        self.call("POST", "/window/profiles", {"name": "laptop"})
        self.call("PUT", "/window/screens", {"screens": [{"name": "eDP-1"}]})

        status, offer = self.call("GET", "/window/geometry")
        named = {profile["name"]: profile for profile in offer["profiles"]}

        self.assertEqual(["Application defaults", "desk-home", "laptop"], [p["name"] for p in offer["profiles"]])
        self.assertEqual((1400, False), (named["desk-home"]["width"], named["desk-home"]["screen_connected"]))
        self.assertEqual((1366, True), (named["laptop"]["width"], named["laptop"]["screen_connected"]))
        self.assertEqual(1366, offer["recorded"]["width"])

    def test_a_profile_can_be_forgotten_and_naming_needs_a_name(self):
        self.call("PUT", "/window/geometry", LAST_TIME)
        self.call("POST", "/window/profiles", {"name": "desk-office"})

        status, forgotten = self.call("DELETE", "/window/profiles/desk-office")
        status_blank, blank = self.call("POST", "/window/profiles", {"name": " "})
        left = [profile["name"] for profile in self.call("GET", "/window/geometry")[1]["profiles"]]

        self.assertEqual((200, ["Application defaults"]), (status, left))
        self.assertEqual(400, status_blank)

    def test_the_first_profile_brings_application_defaults_which_cannot_be_deleted(self):
        self.call("PUT", "/window/geometry", LAST_TIME)
        status_none, before = self.call("GET", "/window/geometry")
        self.call("POST", "/window/profiles", {"name": "laptop"})

        status, offer = self.call("GET", "/window/geometry")
        status_delete, refused = self.call("DELETE", "/window/profiles/Application%20defaults")
        status_name, taken = self.call("POST", "/window/profiles", {"name": "Application defaults"})

        self.assertEqual([], before["profiles"])
        self.assertEqual({"name": "Application defaults", "application_defaults": True, "screen_connected": True},
                         offer["profiles"][0])
        self.assertEqual((400, 400), (status_delete, status_name))
        self.assertIn("can't be deleted", refused["error"])

    def test_the_popup_lists_profiles_one_per_line_with_delete_but_none_for_the_defaults(self):
        window_gardens.start_from_sample(self.window, "spring")
        page = webview.render("/shop", self.window)[1]

        self.assertIn('lines.className = "window-profiles";', page)
        self.assertIn('forget.textContent = "Delete";', page)
        self.assertIn("this can't be undone.\")) return;", page)
        self.assertIn('choose.textContent = profile.name + ": the window\'s starting size, centered";', page)
        self.assertIn('window.location.href = "/window/restore?default=1";', page)
        self.assertNotIn("Restore defaults</button>", page)

    def test_the_window_restores_its_starting_size_centered(self):
        with open(os.path.join(ROOT, "desktop", "src-tauri", "src", "main.rs"), encoding="utf-8") as source:
            code = source.read()

        self.assertIn('if asked.get("default").map(String::as_str) == Some("1") {', code)
        self.assertIn("let _ = window.center();", code)

    def test_each_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        self.assertIn("get", description["paths"]["/api/v1/window/geometry"])
        self.assertIn("put", description["paths"]["/api/v1/window/geometry"])
        self.assertIn("put", description["paths"]["/api/v1/window/screens"])
        self.assertIn("post", description["paths"]["/api/v1/window/profiles"])
        self.assertIn("delete", description["paths"]["/api/v1/window/profiles/{name}"])

    def test_the_window_records_on_a_clean_close_and_restores_on_request(self):
        with open(os.path.join(ROOT, "desktop", "src-tauri", "src", "main.rs"), encoding="utf-8") as source:
            code = source.read()

        self.assertIn("WindowEvent::CloseRequested", code)
        self.assertIn('const RESTORE_PATH: &str = "%s";' % webview.RESTORE_PATH, code)
        self.assertIn("if !screen_connected {", code)


if __name__ == "__main__":
    unittest.main()


class TourAndWindowShareNoTableTest(unittest.TestCase):
    """#483 with #546: the tour's answer and the window's size and place are kept apart, so closing the window doesn't
    bring the tour's offer back, and the tour's answer alone isn't taken for a size and place (@hesco, in chat,
    2026-12-24 23:53)."""

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-483-tour-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name, "APPDATA": os.path.join(self.home.name, "AppData")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.home.cleanup()

    def test_closing_the_window_keeps_the_tour_s_answer(self):
        from garden import window_gardens
        window = mock.Mock(data_folder="/somewhere")

        window_gardens.tour_offered()
        window_geometry.record({"x": 10, "y": 20, "width": 1100, "height": 800, "screen": "DP-1"})

        self.assertFalse(window_gardens.tour_offer_due(window))
        self.assertEqual(1100, window_geometry.offer()["recorded"]["width"])

    def test_the_tour_s_old_answer_alone_is_not_a_size_and_place(self):
        settings = gardens.user_settings()
        settings["window"] = {"tour_offered": True}
        gardens.save_user_settings(settings)

        self.assertIsNone(window_geometry.offer()["recorded"])
