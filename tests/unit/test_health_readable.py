"""#493: the Health page says what each finding is without relying on color, and links to the Works on my platform
form with garden doctor --report filled in."""
import os
import re
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from garden import api, doctor, feedback, webview, window_gardens  # noqa: E402


class HealthReadableTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-493-")
        self.addCleanup(self.home.cleanup)
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)

        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "spring")

    def page_with(self, findings):
        with mock.patch.object(doctor, "diagnose", return_value=findings):
            return webview.render("/doctor", self.window)[1]

    def finding(self, level, text):
        return doctor.Finding(level=level, text=text, how_to_fix=None, section="Checks")

    def test_each_finding_says_what_it_is_in_a_word_and_a_symbol(self):
        page = self.page_with([self.finding("ok", "fine"), self.finding("warn", "careful"),
                               self.finding("fail", "broken")])

        self.assertIn("<span class='health-label'>✗ FAIL</span> broken", page)
        self.assertIn("<span class='health-label'>⚠ warning</span> careful", page)
        self.assertIn("<span class='health-label'>✓ ok</span> fine", page)

    def test_failures_come_first_after_a_count(self):
        page = self.page_with([self.finding("ok", "fine"), self.finding("warn", "careful"),
                               self.finding("fail", "broken")])
        levels = re.findall(r"<li class='finding-(\w+)'>", page)

        self.assertEqual(["fail", "warn", "ok"], levels)
        self.assertIn("1 failure and 1 warning, listed first.", page)

    def test_failures_stand_out_by_weight_fill_and_border_not_color_alone(self):
        page = self.page_with([self.finding("fail", "broken")])
        rule = re.search(r"li\.finding-fail \{([^}]*)\}", page).group(1)

        for part in ("background:", "border-left: 8px solid", "font-weight: 600"):
            self.assertIn(part, rule)

    def test_the_link_opens_the_form_with_the_plain_report_in_it(self):
        with mock.patch.object(doctor, "report_text", return_value="garden doctor --report\nok    fine"), \
             mock.patch("webbrowser.open") as opened:
            status, answer = api.handle("POST", "/api/v1/feedback/works-with-report", self.window.data_folder, {},
                                        {}, window=self.window)

        query = urllib.parse.parse_qs(urllib.parse.urlsplit(answer["opened"]).query)
        self.assertEqual(200, status)
        self.assertEqual(["4_works_on_my_platform.yml"], query["template"])
        self.assertEqual(["garden doctor --report\nok    fine"], query["doctor_report"])
        self.assertEqual([mock.call(answer["opened"])], opened.call_args_list)
        self.assertIn("openWorksWithReport()", webview.render("/doctor", self.window)[1])

    def test_the_report_has_no_color_and_no_home_folder(self):
        report = doctor.report_text(self.window.data_folder)

        self.assertTrue(report.startswith("garden doctor --report, "))
        self.assertNotIn("\x1b[", report)
        self.assertNotIn(self.home.name, report)

    def test_a_long_report_is_cut_and_says_so(self):
        report = "\n".join("ok    line %d of a long report" % number for number in range(1000))
        address = feedback.works_address(report)
        kept = urllib.parse.parse_qs(urllib.parse.urlsplit(address).query)["doctor_report"][0]

        self.assertLessEqual(len(address), feedback.LONGEST_ADDRESS)
        self.assertTrue(kept.endswith("paste all of it here in place of this)"))
        self.assertTrue(kept.startswith("ok    line 0 of a long report"))


if __name__ == "__main__":
    unittest.main()
