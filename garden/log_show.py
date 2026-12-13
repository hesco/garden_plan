"""`garden log show ID`: one log entry in full: every column, its related rows, and what it replaced (#154)."""
import json

from . import db, journal
from .cli import OK

TARGET, NAME, HELP = "log", "show", "one entry in full (ID, or its first characters)"


def add_arguments(p):
    p.add_argument("entry_id", metavar="ID")
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        entry = journal.find(connection, a.entry_id)
    finally:
        connection.close()
    if a.json:
        print(json.dumps(entry, indent=2, default=str))
        return OK
    for column, value in entry.items():
        if column != "related" and value not in (None, ""):
            out.info("%-12s %s" % (column, value))
    for table, rows in entry["related"].items():
        for row in rows:
            out.info("%-12s %s" % (table, ", ".join("%s %s" % (c, v) for c, v in row.items()
                                                   if c != "journal_id" and v not in (None, ""))))
    return OK
