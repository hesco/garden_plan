"""`garden data sql`: read-only SQL query, CSV output."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'sql', 'read-only SQL query, CSV output'


def add_arguments(p):
    p.add_argument("query", metavar="SQL")


def run(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    con.execute("PRAGMA query_only = ON")
    try:
        cur = con.execute(a.query)
    except sqlite3.Error as e:
        raise GardenError("SQL error: %s" % e)
    w = csv.writer(sys.stdout, lineterminator="\n")
    if cur.description:
        w.writerow([d[0] for d in cur.description])
        for r in cur:
            w.writerow([textio.fmt(v) for v in r])
    con.close()
    return OK
