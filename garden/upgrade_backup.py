"""`garden upgrade backup`: copy the database and archive the garden's text before an upgrade (#151).

The backups go to upgrade.backup_dir (default ~/.backups/garden/), one folder per month (YYYY/MM), outside the garden so they
survive it; --backup-dir overrides. Their names say which garden, version and schema they hold (#151 Q4)."""
from . import config, db, upgrade
from .cli import OK

TARGET, NAME, HELP = 'upgrade', 'backup', "before an upgrade: copy the database and archive this garden's text"


def add_arguments(p):
    p.add_argument("--backup-dir", metavar="DIR",
                   help="where to put the backup (default: upgrade.backup_dir in garden.toml, else ~/.backups/garden)")


def configured_backup_dir(a):
    """--backup-dir, else upgrade.backup_dir from the garden's garden.toml, else the default."""
    if getattr(a, "backup_dir", None):
        return a.backup_dir
    try:
        _, settings = config.locate(getattr(a, "data_dir", None))
    except Exception:
        settings = {}
    return config.get(settings, "upgrade.backup_dir", upgrade.DEFAULT_BACKUP_DIR)


def run(a, out):
    root = db.data_dir(a.data_dir)
    folder = upgrade.backup_dir(configured_backup_dir(a))
    if a.dry_run:
        out.info("Would copy %s and archive the text of %s into %s/YYYY/MM/." % (db.db_path(root), root, folder))
        return OK

    saved = upgrade.backup(root, folder)
    if saved["database"]:
        out.info("database: " + saved["database"])
    else:
        out.info("database: none yet (%s)" % db.db_path(root))
    out.info("text:     " + saved["text"])
    out.info("(garden %s, schema %s)" % (saved["version"], saved["schema"] if saved["schema"] is not None else "none"))
    if saved["stale_text"]:
        out.info("WARN  %d text file(s) are behind the database; the database copy has those changes. "
                 "`garden data dump` first puts them in the text too." % len(saved["stale_text"]))
    out.info("To restore: copy the database back to %s, or unpack the text and run `garden data load`."
             % db.db_path(root))
    return OK
