"""`garden data migrate`: apply schema migrations (backs up first; dataops.migrate_database).

`--to N` takes the database to schema version N, down as well as up: a revert drops what the newer versions added
(the garden log's tables, say), data included, after a backup, and asks first. For going back to an older garden;
the tests take every version down and up again (docs/CONTRIBUTING.md, "Changing the database schema")."""
from . import dataops, db, schema
from .cli import NOTHING, OK, confirm

TARGET, NAME, HELP = 'data', 'migrate', 'apply schema migrations (backs up first); --to N to go back'
migrate = dataops.migrate                  # kept importable here for older callers


def add_arguments(p):
    p.add_argument("--to", type=int, metavar="N",
                   help="schema version to go to (default: this garden's, v%d); lower reverts" % schema.SCHEMA_VERSION)


def run(a, out):
    root = db.data_dir(a.data_dir)
    if a.to is not None and a.to < db_version(root):
        return revert(a, out, root)
    version, pending = dataops.pending_migrations(root)
    if a.to is not None:
        pending = [number for number in pending if number <= a.to]
    if not pending:
        out.info("Schema is current (v%d). Nothing to migrate." % version)
        return NOTHING
    if a.dry_run:
        out.info("Would migrate %s from v%d through %s." % (db.db_path(root), version,
                                                             ", ".join("v%d" % number for number in pending)))
        return OK
    migrated = dataops.migrate_database(root, pending[-1])
    out.info("backup: %s" % migrated["backup"])
    out.info("Migrated to v%d (%s)." % (migrated["done"][-1], ", ".join("v%d" % number for number in migrated["done"])))
    return OK


def db_version(root):
    connection = db.connect(root, check_version=False)
    try:
        return db.user_version(connection)
    finally:
        connection.close()


def revert(a, out, root):
    version = db_version(root)
    steps = ", ".join("v%d" % number for number in range(version, a.to, -1))
    out.info("Reverting %s from v%d to v%d (undoing %s) drops what those versions added, data included."
             % (db.db_path(root), version, a.to, steps))
    if a.dry_run or not confirm(a, out, "Revert to schema v%d" % a.to):
        return NOTHING
    reverted = dataops.migrate_database(root, a.to)
    out.info("backup: %s" % reverted["backup"])
    out.info("Reverted to v%d. This garden (v%d) won't open it until `garden data migrate`; an older garden will."
             % (a.to, schema.SCHEMA_VERSION))
    return OK
