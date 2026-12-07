"""#50: colour on a terminal (red errors, yellow warnings, green ok), never into a pipe, a file, with --no-color or
NO_COLOR."""
import io
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from garden import cli                                      # noqa: E402

RED, YELLOW, GREEN, RESET = "\033[31m", "\033[33m", "\033[32m", "\033[0m"


class Terminal(io.StringIO):
    def isatty(self):
        return True


def options(**overrides):
    values = {"quiet": False, "verbose": False, "no_color": False}
    values.update(overrides)
    return types.SimpleNamespace(**values)


class ColourTest(unittest.TestCase):
    def test_which_lines_get_which_colour(self):
        self.assertEqual(cli.line_colour("FAIL  database schema v1"), "red")
        self.assertEqual(cli.line_colour("ERROR plantings: duplicate key"), "red")
        self.assertEqual(cli.line_colour("not ok 42 test_stale_row"), "red")
        self.assertEqual(cli.line_colour("WARN  text dump differs"), "yellow")
        self.assertEqual(cli.line_colour("WARNING pair out of sync: basil"), "yellow")
        self.assertEqual(cli.line_colour("  ! grows best in 20 gal bags"), "yellow")
        self.assertEqual(cli.line_colour("ok    Python 3.13"), "green")
        self.assertIsNone(cli.line_colour("Built garden_plan_2027.ods"))
        self.assertIsNone(cli.line_colour("okra (variety TBD)"), "a word that starts with ok is not ok")

    def test_only_on_a_terminal_and_never_when_asked_not_to(self):
        self.assertTrue(cli.wants_colour(Terminal(), environment={}))
        self.assertFalse(cli.wants_colour(io.StringIO(), environment={}), "a pipe or a file")
        self.assertFalse(cli.wants_colour(Terminal(), no_color=True, environment={}))
        self.assertFalse(cli.wants_colour(Terminal(), environment={"NO_COLOR": "1"}))
        self.assertFalse(cli.wants_colour(Terminal(), environment={"TERM": "dumb"}))

    def test_out_paints_on_a_terminal(self):
        terminal, errors = Terminal(), Terminal()
        with mock.patch.object(sys, "stdout", terminal), mock.patch.object(sys, "stderr", errors), \
                mock.patch.dict(os.environ, {}, clear=True):
            out = cli.Out(options())
            out.info("ok    LibreOffice")
            out.info("Report from the database")
            out.err("garden: no such variety")
        self.assertEqual(terminal.getvalue(), GREEN + "ok    LibreOffice" + RESET + "\nReport from the database\n")
        self.assertEqual(errors.getvalue(), RED + "garden: no such variety" + RESET + "\n")

    def test_out_is_plain_with_no_color_and_in_pipes(self):
        for stream, no_color in ((Terminal(), True), (io.StringIO(), False)):
            with mock.patch.object(sys, "stdout", stream), mock.patch.dict(os.environ, {}, clear=True):
                cli.Out(options(no_color=no_color)).info("FAIL  something", "and more")
            self.assertEqual(stream.getvalue(), "FAIL  something and more\n")


if __name__ == "__main__":
    unittest.main()
