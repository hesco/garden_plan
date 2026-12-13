"""The prompts of `garden log` (#234): which kind of reference first, then which one; cli.ask's default and Ctrl-D."""
import argparse
import io
import unittest
from unittest import mock

from garden import cli, journal, log_entry


def interactive(answers):
    """Patches that make cli.ask see a terminal, and type `answers` one per prompt."""
    typed = iter(answers)

    def fake_input(prompt):
        fake_input.prompts.append(prompt)
        answer = next(typed)
        if answer is EOFError:
            raise EOFError
        return answer

    fake_input.prompts = []
    return fake_input


class AskTest(unittest.TestCase):
    """cli.ask: shows a default only when there is one; Ctrl-D is the same as Enter."""

    def setUp(self):
        self.args = argparse.Namespace(yes=False)
        self.terminal = mock.patch("sys.stdin.isatty", return_value=True)
        self.terminal.start()
        self.addCleanup(self.terminal.stop)

    def test_no_empty_brackets_without_a_default(self):
        fake_input = interactive(["7", "Lawrence"])
        with mock.patch("builtins.input", fake_input):
            cli.ask(self.args, "How many", None)
            cli.ask(self.args, "Town", "")

        self.assertEqual(fake_input.prompts, ["How many: ", "Town: "])

    def test_a_default_is_shown_in_brackets(self):
        fake_input = interactive([""])
        with mock.patch("builtins.input", fake_input):
            answer = cli.ask(self.args, "Window", 1, int)

        self.assertEqual(fake_input.prompts, ["Window [1]: "])
        self.assertEqual(answer, 1)

    def test_end_of_input_gives_the_default(self):
        fake_input = interactive([EOFError])
        with mock.patch("builtins.input", fake_input), mock.patch("sys.stdout", io.StringIO()):
            answer = cli.ask(self.args, "How many", None)

        self.assertIsNone(answer)


class WhichReferenceTest(unittest.TestCase):
    """An entry about "a planting or a variety" asks which kind first, so the answer lands in that kind's column."""

    def setUp(self):
        self.args = argparse.Namespace(yes=False)
        self.terminal = mock.patch("sys.stdin.isatty", return_value=True)
        self.terminal.start()
        self.addCleanup(self.terminal.stop)
        self.harvest = journal.entry_type("harvest")

    def ask_for(self, answers):
        values = {"quantity": "2", "unit": "lb"}
        fake_input = interactive(answers)
        with mock.patch("builtins.input", fake_input), mock.patch("sys.stdout", io.StringIO()):
            log_entry.ask_for_missing(self.harvest, values, self.args)
        return values, fake_input.prompts

    def test_a_variety_answer_goes_in_the_variety_column(self):
        values, prompts = self.ask_for(["v", "s1"])

        self.assertEqual(values.get("variety"), "s1")
        self.assertNotIn("planting", values)
        self.assertTrue(prompts[0].startswith("  A planting or a variety? (planting/variety)"))
        self.assertTrue(prompts[1].startswith("  Which variety"))

    def test_a_planting_answer_goes_in_the_planting_column(self):
        values, prompts = self.ask_for(["planting", "s1"])

        self.assertEqual(values.get("planting"), "s1")
        self.assertNotIn("variety", values)

    def test_an_unclear_kind_is_asked_again(self):
        values, prompts = self.ask_for(["x", "var", "s1"])

        self.assertEqual(values.get("variety"), "s1")
        self.assertEqual(len(prompts), 3)

    def test_enter_leaves_it_for_the_warning(self):
        values, prompts = self.ask_for([""])

        self.assertNotIn("planting", values)
        self.assertNotIn("variety", values)
        self.assertEqual(len(prompts), 1)

    def test_one_of_takes_the_first_letters(self):
        names = ("planting", "variety")

        self.assertEqual(log_entry._one_of("p", names), "planting")
        self.assertEqual(log_entry._one_of("VAR", names), "variety")
        with self.assertRaises(ValueError):
            log_entry._one_of("x", names)


if __name__ == "__main__":
    unittest.main()
