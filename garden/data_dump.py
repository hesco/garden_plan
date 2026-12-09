"""`garden data dump`: write sorted CSV/JSON text from the database (dataops.dump_text)."""
import os

from . import dataops, db
from .cli import OK, NOTHING, PROBLEMS

TARGET, NAME, HELP = 'data', 'dump', 'write sorted CSV/JSON text from the database'


def add_arguments(p):
    p.add_argument("--check", action="store_true", help="exit 4 if the text is stale; write nothing")


def run(a, out):
    root = db.data_dir(a.data_dir)
    if a.check:
        stale = dataops.stale_text(root)
        if stale:
            out.info("Text dump is stale (database differs) in %s:" % root)
            for path in stale:
                out.info("  " + path)
            return PROBLEMS
        out.info("Text dump is up to date.")
        return OK

    if a.dry_run:
        stale = dataops.stale_text(root)
        if not stale:
            out.info("Nothing to dump: text already matches the database.")
            return NOTHING
        out.info("Would write:")
        for path in stale:
            out.info("  " + os.path.join(root, path))
        return OK

    dumped = dataops.dump_text(root)
    for path in dumped["calculated"] + dumped["written"]:
        out.info("wrote " + path)
    if dumped["skipped"]:
        out.info("Note: %s. The shared data is dumped." % dumped["skipped"])
    if not dumped["written"]:
        out.info("Nothing to dump: text already matches the database.")
        return NOTHING
    return OK
