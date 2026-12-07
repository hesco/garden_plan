"""`garden sheet pull`: bring your edits in the workbook back into the database."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'sheet', 'pull', 'bring your edits in the workbook back into the database'
DEFAULTS = {'output': None}


def add_arguments(p):
    p.add_argument("file", metavar="FILE", nargs="?")
    p.add_argument("--force", action="store_true", help="pull even if the database changed after the build")


def run(a, out, status_only=False):
    from . import sheet
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=status_only or a.dry_run)
    src = sheet_path(a, root, con)
    if not os.path.exists(src):
        raise GardenError("No workbook at %s. Run `garden sheet build`." % src)
    stamp = sheet.user_props(src).get(sheet.PROP_BUILD)
    if stamp is None:
        raise GardenError("%s was not made by `garden sheet build` (no build stamp); import it with "
                          "`garden data import-ods` instead." % src)
    now = sheet.db_hash(con)
    synced = dict(con.execute("SELECT key, value FROM meta").fetchall()).get("sheet_synced:" + stamp)
    db_moved = now not in (stamp, synced)
    changes = sheet.diff_sheet(con, src)
    n = print_changes(changes, out)
    if db_moved:
        out.info("The database changed after %s was built." % os.path.basename(src))
    if status_only:
        out.info("%d edit(s) in %s not yet pulled." % (n, src))
        return OK if n else NOTHING
    if not n:
        out.info("Nothing to pull.")
        return NOTHING
    if db_moved and not a.force:
        out.err("Refusing to pull: rebuild the sheet (`garden sheet build`) and redo the edits, or pull with --force "
                "(sheet values win for the cells listed above).")
        return ERROR
    if a.dry_run:
        out.info("Dry run: %d change(s) would be pulled." % n)
        return OK
    out.info("backup: %s" % db.backup(db.db_path(root), root, "before-pull"))
    with con:
        sheet.apply_changes(con, changes)
        con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("sheet_synced:" + stamp, sheet.db_hash(con)))
    out.info("Pulled %d change(s). Next: `garden data check`, `garden data dump`." % n)
    return OK
