"""#483: the desktop window's size and place, recorded on a clean close and offered back (never restored by itself)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, webview, window_geometry, window_gardens  # noqa: E402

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

    def test_each_route_is_in_the_openapi_description(self):
        status, description = self.call("GET", "/openapi.json")

        self.assertIn("get", description["paths"]["/api/v1/window/geometry"])
        self.assertIn("put", description["paths"]["/api/v1/window/geometry"])
        self.assertIn("put", description["paths"]["/api/v1/window/screens"])

    def test_the_window_records_on_a_clean_close_and_restores_on_request(self):
        with open(os.path.join(ROOT, "desktop", "src-tauri", "src", "main.rs"), encoding="utf-8") as source:
            code = source.read()

        self.assertIn("WindowEvent::CloseRequested", code)
        self.assertIn('const RESTORE_PATH: &str = "%s";' % webview.RESTORE_PATH, code)
        self.assertIn("if !screen_connected {", code)


if __name__ == "__main__":
    unittest.main()
