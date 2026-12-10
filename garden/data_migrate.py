"""`garden data migrate`: apply schema migrations (backs up first; dataops.migrate_database)."""
from . import dataops, db
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'data', 'migrate', 'apply schema migrations (backs up first)'
migrate = dataops.migrate                  # kept importable here for older callers


def add_arguments(p):
    pass


def run(a, out):
    root = db.data_dir(a.data_dir)
    version, pending = dataops.pending_migrations(root)
    if not pending:
        out.info("Schema is current (v%d). Nothing to migrate." % version)
        return NOTHING
    if a.dry_run:
        out.info("Would migrate %s from v%d through %s." % (db.db_path(root), version,
                                                             ", ".join("v%d" % number for number in pending)))
        return OK
    migrated = dataops.migrate_database(root)
    out.info("backup: %s" % migrated["backup"])
    out.info("Migrated to v%d (%s)." % (migrated["done"][-1], ", ".join("v%d" % number for number in migrated["done"])))
    return OK
