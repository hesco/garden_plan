"""`garden data dump`: write sorted CSV/JSON text from the database."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'dump', 'write sorted CSV/JSON text from the database'


def add_arguments(p):
    p.add_argument("--check", action="store_true", help="exit 4 if the text is stale; write nothing")


def run(a, out):
    root = db.data_dir(a.data_dir)
    if not a.check and not a.dry_run:
        from . import model
        connection = db.connect(root)
        try:
            outcome = model.update(connection, root, skip_if_no_plan=True)
            for path in outcome["written"]:
                out.info("wrote " + path)
            if outcome["skipped"]:
                out.info("Note: %s. The shared data is dumped." % outcome["skipped"])
        finally:
            connection.close()
    con = db.connect(root, readonly=True)
    stale = textio.stale_files(con, root)
    texts = textio.render_all(con) if stale else {}
    con.close()
    if a.check:
        if stale:
            out.info("Text dump is stale (database differs) in %s:" % root)
            for p in stale:
                out.info("  " + p)
            return PROBLEMS
        out.info("Text dump is up to date.")
        return OK
    if not stale:
        out.info("Nothing to dump: text already matches the database.")
        return NOTHING
    if a.dry_run:
        out.info("Would write:")
        for p in stale:
            out.info("  " + os.path.join(root, p))
        return OK
    for rel in stale:
        textio.write_if_changed(os.path.join(root, rel), texts[rel])
        out.info("wrote " + os.path.join(root, rel))
    return OK
