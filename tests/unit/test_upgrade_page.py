"""#560: the Upgrade page in the window: which version this is, a check for a newer one, then docs/app/upgrade.md
(@hesco, in chat, 2026-12-24 21:28)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, upgrade, webview, window_gardens  # noqa: E402


class UpgradePageTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-560-")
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

    def test_the_page_says_which_version_then_offers_the_check_then_the_guide(self):
        page = webview.render("/upgrade", self.window)[1]

        version_at = page.index("<b id='upgrade-current'>%s</b>" % upgrade.current_version())
        button_at = page.index("<button id='upgrade-check' onclick='checkForUpgrade(this)'>Check for upgrades</button>")
        guide_at = page.index("<article id='upgrade-guide'")
        self.assertLess(version_at, button_at)
        self.assertLess(button_at, guide_at)
        self.assertIn("What happens to my gardens?", page)
        self.assertIn("Why isn", page)

    def test_the_check_answers_at_once_and_says_why_when_it_could_not_check(self):
        start = webview.SCRIPT.index("function checkForUpgrade(button) {")
        script = webview.SCRIPT[start:webview.SCRIPT.index("\n}\n", start)]

        self.assertIn('working(button, "Checking…")', script)
        self.assertIn('"Couldn\'t check: " + found.note', script)

    def test_the_route_returns_what_garden_upgrade_check_finds(self):
        found = {"kind": "tarball", "current": "1.0.0", "checked": False, "newer": [], "latest": None, "notes": [],
                 "note": "offline: couldn't check", "checked_at": "2026-12-24T21:00:00", "source": None,
                 "channel": "stable"}
        with mock.patch.object(upgrade, "check", return_value=found), mock.patch.object(upgrade, "save_answer"):
            status, answer = api.handle("GET", "/api/v1/upgrade/check", None, {}, None, window=self.window)

        self.assertEqual((200, False, "offline: couldn't check"), (status, answer["checked"], answer["note"]))


if __name__ == "__main__":
    unittest.main()
