"""`garden log import FILE`: merge entries made elsewhere (a phone, another computer: `garden log export`) into
this garden's log (#154). Entries already here, by id, are skipped, so importing a file twice changes nothing (Q4,
Q6); each entry keeps the source it was made on (or, if it has none, the file's name)."""
import json
import os

from . import db, journal
from .cli import NOTHING, OK

TARGET, NAME, HELP = "log", "import", "merge entries from another device (ids already here are skipped)"


def add_arguments(p):
    p.add_argument("file", metavar="FILE", help="a garden log export (JSON)")


def run(a, out):
    with open(a.file, encoding="utf-8") as file:
        document = json.load(file)
    connection = db.connect(db.data_dir(a.data_dir), readonly=a.dry_run)
    try:
        if a.dry_run:
            known = {row[0] for row in connection.execute("SELECT id FROM journal")}
            new = [entry for entry in document.get("entries", []) if entry["id"] not in known]
            out.info("Would add %d entries, skip %d already here." % (len(new), len(document.get("entries", [])) - len(new)))
            return OK
        merged = journal.import_entries(connection, document, source="file:%s" % os.path.basename(a.file))
    finally:
        connection.close()
    out.info("ok    added %d entries, skipped %d already here" % (merged["added"], merged["skipped"]))
    return OK if merged["added"] else NOTHING
