"""Every command's --help renders. argparse formats help text with %, so one stray % in any help string makes
that command's --help crash (it did for `garden init`, whose frost-probability question says "%")."""
import argparse
import unittest

from garden import cli


def all_parsers(parser):
    """The parser and every subcommand parser under it, depth first."""
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for subparser in action.choices.values():
                yield from all_parsers(subparser)


class HelpTest(unittest.TestCase):
    def test_every_command_help_renders(self):
        for parser in all_parsers(cli.build_parser()):
            with self.subTest(command=parser.prog):
                self.assertIn("usage:", parser.format_help())


if __name__ == "__main__":
    unittest.main()
