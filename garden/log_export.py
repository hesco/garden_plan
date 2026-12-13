"""`garden log export FILE`: the whole log, history included, as JSON for `garden log import` on another device or
garden (#154). `-` writes to the screen."""
import json
import sys

from . import db, journal
from .cli import OK

TARGET, NAME, HELP = "log", "export", "the log as JSON, for garden log import elsewhere"


def add_arguments(p):
    p.add_argument("file", metavar="FILE", help="where to write it (- for the screen)")
    p.add_argument("--since", metavar="YYYY-MM-DD", help="only entries from this date")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        document = journal.export_entries(connection, a.since)
    finally:
        connection.close()
    text = json.dumps(document, indent=2, default=str) + "\n"
    if a.file == "-":
        sys.stdout.write(text)
        return OK
    with open(a.file, "w", encoding="utf-8") as file:
        file.write(text)
    out.info("ok    %d entries -> %s" % (len(document["entries"]), a.file))
    return OK
