"""#363: when garden hits a bug, a plain message instead of a traceback, the traceback saved to a file, and how to
report it; on the command line and in the window."""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from garden import cli, crash, serve  # noqa: E402


def broken(*arguments, **keywords):
    raise RuntimeError("something garden didn't expect")


class CommandLineBugTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-363-")
        environment = {"HOME": self.home.name, "XDG_CONFIG_HOME": os.path.join(self.home.name, ".config"),
                       "XDG_CACHE_HOME": os.path.join(self.home.name, ".cache")}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(crash.TRACEBACK_VARIABLE, None)
        self.data = os.path.join(self.home.name, "g", "data")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main(["init", os.path.join(self.home.name, "g"), "--non-interactive", "--no-default", "--no-link",
                      "--year", "2027"])

    def tearDown(self):
        self.home.cleanup()

    def run_broken_command(self, *extra):
        errors = io.StringIO()
        with mock.patch("garden.find.run", broken), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(errors):
            code = cli.main(["--data-dir", self.data] + list(extra) + ["find", "kale"])
        return code, errors.getvalue()

    def test_a_bug_prints_a_plain_message_not_a_traceback(self):
        code, said = self.run_broken_command()

        self.assertEqual(cli.ERROR, code)
        self.assertIn("garden hit a bug while running `garden", said)
        self.assertIn("This is a bug in garden, not something you did.", said)
        self.assertIn("The error: RuntimeError: something garden didn't expect", said)
        self.assertIn(crash.REPORT_FORM, said)
        self.assertNotIn("Traceback (most recent call last)", said)

    def test_the_traceback_is_saved_in_the_gardens_crashes_folder_and_named(self):
        code, said = self.run_broken_command()

        folder = os.path.join(self.data, "local", "crashes")
        saved = os.listdir(folder)
        self.assertEqual(1, len(saved))
        self.assertIn(os.path.join(folder, saved[0]), said)
        with open(os.path.join(folder, saved[0]), encoding="utf-8") as crash_file:
            details = crash_file.read()
        for expected in ("garden:", "python:", "platform:", "find kale", "Traceback (most recent call last)"):
            self.assertIn(expected, details)

    def test_verbose_or_the_variable_prints_the_traceback_too(self):
        code, said = self.run_broken_command("-v")
        self.assertIn("Traceback (most recent call last)", said)

        with mock.patch.dict(os.environ, {crash.TRACEBACK_VARIABLE: "1"}):
            code, said = self.run_broken_command()
        self.assertIn("Traceback (most recent call last)", said)
        self.assertEqual(cli.ERROR, code)


class WindowBugTest(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="garden-363w-")
        patcher = mock.patch.dict(os.environ, {"HOME": self.home.name,
                                               "XDG_CACHE_HOME": os.path.join(self.home.name, ".cache")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = serve.make_server(None, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.home.cleanup()

    def get(self, path):
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path)) as response:
                return response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as answer:
            return answer.code, answer.read().decode("utf-8")

    def test_a_page_that_breaks_shows_the_plain_message(self):
        with mock.patch("garden.webview.render", broken):
            status, page = self.get("/")

        self.assertEqual(500, status)
        self.assertIn("Something broke", page)
        self.assertIn("This is a bug in garden, not something you did.", page)
        self.assertNotIn("Traceback", page)

    def test_an_api_call_that_breaks_answers_with_the_message_as_its_error(self):
        with mock.patch("garden.api.handle", broken):
            status, text = self.get("/api/v1/gardens")

        answer = json.loads(text)
        self.assertEqual(500, status)
        self.assertTrue(answer["bug"])
        self.assertIn("This is a bug in garden", answer["error"])
        self.assertTrue(os.path.exists(answer["details_file"]))


if __name__ == "__main__":
    unittest.main()
