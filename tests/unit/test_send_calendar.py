"""#487: send the plan's calendar on: Email it now; the phone app, a QR code and a subscription labeled coming soon."""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import api, report_window, webview, window_gardens  # noqa: E402
from garden.db import GardenError  # noqa: E402


class SendCalendarTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-487-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "USERPROFILE": self.home.name}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        for variable in ("GARDEN_HOME", "GARDEN_OPEN", "GARDEN_OPEN_NAME"):
            os.environ.pop(variable, None)
        self.window = window_gardens.WindowGarden(None)
        window_gardens.start_from_sample(self.window, "spring")
        self.calendar = api.handle("POST", "/api/v1/calendar", self.window.data_folder, {}, {},
                                   window=self.window)[1]["path"]

    def tearDown(self):
        self.home.cleanup()

    def test_on_linux_the_mail_program_opens_with_the_calendar_attached(self):
        ran = []

        with mock.patch("shutil.which", return_value="/usr/bin/xdg-email"), \
             mock.patch.object(report_window, "mailto_handler", return_value="thunderbird.desktop"):
            report_window.email_file(self.calendar, "The garden plan's calendar", platform="linux", run=ran.append)

        self.assertEqual(["xdg-email", "--subject", "The garden plan's calendar", "--attach", self.calendar], ran[0])

    def test_sylpheed_gets_the_calendar_on_its_own_command_line(self):
        ran = []

        with mock.patch("shutil.which", return_value="/usr/bin/sylpheed"), \
             mock.patch.object(report_window, "mailto_handler", return_value="sylpheed-compose.desktop"):
            report_window.email_file(self.calendar, "The garden plan's calendar", platform="linux", run=ran.append)

        self.assertEqual(["sylpheed", "--compose", "mailto:?subject=The%20garden%20plan%27s%20calendar",
                          "--attach", self.calendar], ran[0])

    def test_sylpheed_named_but_not_installed_falls_back_to_xdg_email(self):
        found = {"xdg-email": "/usr/bin/xdg-email"}

        with mock.patch("shutil.which", side_effect=found.get):
            command = report_window.linux_mail_command(self.calendar, "calendar", default_handler="sylpheed.desktop")

        self.assertEqual("xdg-email", command[0])

    def test_on_windows_outlook_opens_a_message_with_it_attached(self):
        ran = []

        with mock.patch("shutil.which", return_value="C:/Windows/powershell.exe"):
            report_window.email_file(self.calendar, "The garden plan's calendar", platform="win32", run=ran.append)

        self.assertEqual("powershell", ran[0][0])
        self.assertIn("Attachments.Add('%s')" % self.calendar, ran[0][-1])
        self.assertIn("$mail.Display()", ran[0][-1])

    def test_with_no_mail_program_it_says_which_file_to_attach_from_webmail(self):
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaises(GardenError) as raised:
                report_window.email_file(self.calendar, "x", platform="linux", run=lambda command: None)

        self.assertIn("attach %s from your webmail" % self.calendar, str(raised.exception))

    def test_the_route_sends_it_and_is_described(self):
        with mock.patch.object(report_window, "email_file", return_value=self.calendar) as sent:
            status, answer = api.handle("POST", "/api/v1/calendar/email", self.window.data_folder, {}, {},
                                        window=self.window)
        description = api.handle("GET", "/api/v1/openapi.json", self.window.data_folder, {}, None,
                                 window=self.window)[1]

        self.assertEqual((200, self.calendar), (status, answer["attached"]))
        self.assertEqual(self.calendar, sent.call_args[0][0])
        self.assertIn("post", description["paths"]["/api/v1/calendar/email"])

    def test_the_ways_not_built_yet_are_labeled_coming_soon(self):
        page = webview.render("/report", self.window)[1]

        self.assertIn("<button onclick='emailCalendar()'>Email it</button>", page)
        for way in ("Through the garden phone app", "A QR code to scan", "A subscription that keeps up with the plan"):
            self.assertIn("<button disabled>%s (coming soon)</button>" % way, page)


if __name__ == "__main__":
    unittest.main()
