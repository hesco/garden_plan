"""`garden sheet status`: edits in the workbook not yet pulled."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401
from .sheet_pull import run as pull

TARGET, NAME, HELP = 'sheet', 'status', 'edits in the workbook not yet pulled'
DEFAULTS = {'output': None}


def add_arguments(p):
    p.add_argument("file", metavar="FILE", nargs="?")


def run(a, out):
    return pull(a, out, status_only=True)
