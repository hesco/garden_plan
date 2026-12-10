"""The report's message when Playwright's Chromium can't be found: where it looked, so a moved HOME shows (#170)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden.report import render                         # noqa: E402


class ChromiumMessageTest(unittest.TestCase):
    def test_a_throwaway_home_is_named(self):
        message = render.chromium_missing_message({"HOME": "/tmp/tmp.abcd"}, "linux")
        self.assertIn("found none in /tmp/tmp.abcd/.cache/ms-playwright (Playwright's default, under HOME=/tmp/tmp.abcd)",
                      message)
        self.assertIn("export PLAYWRIGHT_BROWSERS_PATH=", message)
        self.assertIn("needs Playwright's Chromium", message)          # the acceptance tests skip on this phrase

    def test_the_environment_variable_wins(self):
        folder, why = render.chromium_search_folder({"HOME": "/h", "PLAYWRIGHT_BROWSERS_PATH": "/opt/pw"}, "linux")
        self.assertEqual((folder, why), ("/opt/pw", "PLAYWRIGHT_BROWSERS_PATH"))

    def test_macos_and_windows_defaults(self):
        self.assertEqual(render.chromium_search_folder({"HOME": "/Users/a"}, "darwin")[0],
                         "/Users/a/Library/Caches/ms-playwright")
        self.assertEqual(render.chromium_search_folder({"HOME": "C:/Users/a", "LOCALAPPDATA": "C:/L"}, "win32")[0],
                         os.path.join("C:/L", "ms-playwright"))


if __name__ == "__main__":
    unittest.main()
