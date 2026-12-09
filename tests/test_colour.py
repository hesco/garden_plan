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

FAIL_STYLE, WARN_STYLE, OK_STYLE, RESET = "\033[1;97;41m", "\033[1;93m", "\033[1;92m", "\033[0m"


class Terminal(io.StringIO):
    def isatty(self):
        return True


def options(**overrides):
    values = {"quiet": False, "verbose": False, "no_color": False}
    values.update(overrides)
    return types.SimpleNamespace(**values)


class ColourTest(unittest.TestCase):
    def test_which_lines_get_which_colour(self):
        self.assertEqual(cli.line_style("FAIL  database schema v1"), "fail")
        self.assertEqual(cli.line_style("ERROR plantings: duplicate key"), "fail")
        self.assertEqual(cli.line_style("not ok 42 test_stale_row"), "fail")
        self.assertEqual(cli.line_style("WARN  text dump differs"), "warn")
        self.assertEqual(cli.line_style("WARNING pair out of sync: basil"), "warn")
        self.assertEqual(cli.line_style("  ! grows best in 20 gal bags"), "warn")
        self.assertEqual(cli.line_style("ok    Python 3.13"), "ok")
        self.assertIsNone(cli.line_style("Built garden_plan_2027.ods"))
        self.assertIsNone(cli.line_style("okra (variety TBD)"), "a word that starts with ok is not ok")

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
        self.assertEqual(terminal.getvalue(), OK_STYLE + "ok    LibreOffice" + RESET + "\nReport from the database\n")
        self.assertEqual(errors.getvalue(), FAIL_STYLE + "garden: no such variety" + RESET + "\n")

    def test_styles_differ_in_more_than_hue(self):
        """For a colour-deficient eye: all bold and bright, and a failure is a solid block (a background)."""
        defaults = cli.styles(environment={})
        self.assertEqual(defaults, {"fail": FAIL_STYLE, "warn": WARN_STYLE, "ok": OK_STYLE})
        self.assertIn(";41", defaults["fail"], "fail has a red background, not only red letters")
        for style in defaults.values():
            self.assertTrue(style.startswith("\033[1;"), "bold")

    def test_garden_colours_overrides_and_a_typo_is_ignored(self):
        chosen = cli.styles(environment={"GARDEN_COLOURS": "ok=1;96:warn=banana:fail=7"})
        self.assertEqual(chosen["ok"], "\033[1;96m")
        self.assertEqual(chosen["warn"], WARN_STYLE, "a malformed entry keeps the default (rule 9)")
        self.assertEqual(chosen["fail"], "\033[7m")

    def test_out_is_plain_with_no_color_and_in_pipes(self):
        for stream, no_color in ((Terminal(), True), (io.StringIO(), False)):
            with mock.patch.object(sys, "stdout", stream), mock.patch.dict(os.environ, {}, clear=True):
                cli.Out(options(no_color=no_color)).info("FAIL  something", "and more")
            self.assertEqual(stream.getvalue(), "FAIL  something and more\n")


if __name__ == "__main__":
    unittest.main()
