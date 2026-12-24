"""The Health page in the desktop app checks what the app uses, not a developer's checkout (#533); garden doctor from
the command line checks everything, as before."""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import doctor, paths

CHECKOUT_ONLY = ("virtualenv", "installed in this environment", "git not found", "LibreOffice", "python3-uno",
                 "Playwright", "Chromium for Playwright", "docs viewer", "garden gardens open", "text dump differs")


def texts(findings):
    return [finding.text for finding in findings]


class InTheDesktopAppTest(unittest.TestCase):
    def diagnose(self, in_app):
        environment = {"GARDEN_DESKTOP_APP": "1"} if in_app else {}
        with mock.patch.dict(os.environ, environment):
            if not in_app:
                os.environ.pop("GARDEN_DESKTOP_APP", None)
            return doctor.diagnose(quick=True)

    def test_the_launcher_marks_the_desktop_app(self):
        with mock.patch.dict(os.environ, {"GARDEN_DESKTOP_APP": "1"}):
            self.assertTrue(paths.in_desktop_app())

    def test_in_the_app_no_check_is_for_a_checkout(self):
        found = texts(self.diagnose(in_app=True))

        for words in CHECKOUT_ONLY:
            self.assertFalse([text for text in found if words in text], words)
        self.assertTrue([text for text in found if text.startswith("the desktop app's own Python")])

    def test_in_the_app_the_report_tools_leave_out_playwright(self):
        report = [text for text in texts(self.diagnose(in_app=True)) if "report modules" in text]

        self.assertEqual(len(report), 1)
        self.assertNotIn("playwright", report[0])

    def test_the_history_check_stays(self):
        self.assertTrue([text for text in texts(self.diagnose(in_app=True)) if "dulwich" in text])

    def test_from_the_command_line_everything_is_checked(self):
        found = texts(self.diagnose(in_app=False))

        self.assertTrue([text for text in found if "virtualenv" in text])
        self.assertFalse([text for text in found if text.startswith("the desktop app's own Python")])


class WindowsBuildTest(unittest.TestCase):
    def test_the_windows_build_carries_dulwich(self):
        with open(os.path.join(ROOT, "desktop", "build_windows.sh")) as build:
            self.assertIn("--collect-all dulwich", build.read())


if __name__ == "__main__":
    unittest.main()
