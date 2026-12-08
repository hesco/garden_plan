"""`garden sheet pull`: bring your edits in the workbook back into the database (sheet.pull_status / pull_edits)."""
import os

from . import db
from .cli import OK, ERROR, NOTHING, print_changes, sheet_path
from .db import GardenError

TARGET, NAME, HELP = 'sheet', 'pull', 'bring your edits in the workbook back into the database'
DEFAULTS = {'output': None}


def add_arguments(p):
    p.add_argument("file", metavar="FILE", nargs="?")
    p.add_argument("--force", action="store_true", help="pull even if the database changed after the build")


def run(a, out, status_only=False):
    from . import sheet
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=status_only or a.dry_run)
    try:
        path = sheet_path(a, root, connection)
        status = sheet.pull_status(connection, path)
        count = print_changes(status["changes"], out)
        if status["database_moved"]:
            out.info("The database changed after %s was built." % os.path.basename(path))
        if status_only:
            out.info("%d edit(s) in %s not yet pulled." % (count, path))
            return OK if count else NOTHING
        if not count:
            out.info("Nothing to pull.")
            return NOTHING
        if status["database_moved"] and not a.force:
            out.err("Refusing to pull: rebuild the sheet (`garden sheet build`) and redo the edits, or pull with "
                    "--force (sheet values win for the cells listed above).")
            return ERROR
        if a.dry_run:
            out.info("Dry run: %d change(s) would be pulled." % count)
            return OK
        try:
            pulled = sheet.pull_edits(connection, root, status, force=a.force)
        except GardenError as error:
            out.err(str(error))
            return ERROR
    finally:
        connection.close()
    out.info("backup: %s" % pulled["backup"])
    out.info("Pulled %d change(s). Next: `garden data check`, `garden data dump`." % pulled["pulled"])
    return OK
