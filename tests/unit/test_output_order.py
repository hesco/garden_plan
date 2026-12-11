"""Lines come out in the order garden writes them, even when stdout and stderr go to the same pipe or file.

Python buffers stdout into a pipe but not stderr, so an error (or confirm's "pass --yes") could land ahead of the
warning that explains it. Seen on #195: a downgrade's WARN showed after "Install garden 90.0.0: pass --yes".
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository

WRITE_INFO_THEN_ERROR = """
import types
from garden import cli
out = cli.Out(types.SimpleNamespace(quiet=False, verbose=False, no_color=True))
out.info("WARN  first, the warning")
out.err("then the error")
"""


class OutputOrderTest(unittest.TestCase):
    def test_an_error_comes_after_the_lines_before_it_in_one_pipe(self):
        environment = dict(os.environ, PYTHONPATH=ROOT)
        environment.pop("PYTHONUNBUFFERED", None)

        finished = subprocess.run([sys.executable, "-c", WRITE_INFO_THEN_ERROR], env=environment,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True)

        self.assertEqual(finished.stdout.splitlines(), ["WARN  first, the warning", "then the error"])


if __name__ == "__main__":
    unittest.main()
