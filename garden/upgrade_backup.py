"""`garden upgrade backup`: copy the database and archive the garden's text before an upgrade (upgrade.backup)."""
from . import db, upgrade
from .cli import OK

TARGET, NAME, HELP = 'upgrade', 'backup', "before an upgrade: copy the database and archive this garden's text"


def add_arguments(p):
    pass


def run(a, out):
    root = db.data_dir(a.data_dir)
    if a.dry_run:
        out.info("Would copy %s and archive the text of %s into %s/local/backup/." % (db.db_path(root), root, root))
        return OK

    saved = upgrade.backup(root)
    if saved["database"]:
        out.info("database: " + saved["database"])
    else:
        out.info("database: none yet (%s)" % db.db_path(root))
    out.info("text:     " + saved["text"])
    if saved["stale_text"]:
        out.info("WARN  %d text file(s) are behind the database; the database copy has those changes. "
                 "`garden data dump` first puts them in the text too." % len(saved["stale_text"]))
    out.info("To restore: copy the database back to %s, or unpack the text and run `garden data load`."
             % db.db_path(root))
    return OK
