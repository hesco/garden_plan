"""`garden data check`: integrity checks; exit 4 on errors."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'check', 'integrity checks; exit 4 on errors'


def add_arguments(p):
    pass


def run(a, out):
    from . import paths
    root, _, how = paths.resolve(a.data_dir)
    out.info("Checking %s (chosen by: %s)" % (root, how))
    con = db.connect(root, readonly=True)
    errs, warns = check.run(con)
    con.close()
    for e in errs:
        out.info("ERROR   " + e)
    for w in warns:
        out.info("WARNING " + w)
    out.info("%d error(s), %d warning(s)." % (len(errs), len(warns)))
    return PROBLEMS if errs else OK
