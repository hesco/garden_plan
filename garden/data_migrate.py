"""`garden data migrate`: apply schema migrations (backs up first)."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'migrate', 'apply schema migrations (backs up first)'


def add_arguments(p):
    pass


def migrate(con, migrations=None, target=None):
    migrations = schema.MIGRATIONS if migrations is None else migrations
    target = schema.SCHEMA_VERSION if target is None else target
    v = db.user_version(con)
    done = []
    while v < target:
        steps = migrations.get(v + 1)
        if steps is None:
            raise GardenError("No migration from schema v%d to v%d." % (v, v + 1))
        with con:
            for sql in steps:
                con.execute(sql)
            con.execute("PRAGMA user_version = %d" % (v + 1))
        v += 1
        done.append(v)
    return done


def run(a, out):
    root = db.data_dir(a.data_dir)
    p = db.db_path(root)
    con = db.connect(root, check_version=False)
    v = db.user_version(con)
    if v == schema.SCHEMA_VERSION:
        out.info("Schema is current (v%d). Nothing to migrate." % v)
        return NOTHING
    if v > schema.SCHEMA_VERSION:
        raise GardenError("Database schema v%d is newer than this garden (v%d)." % (v, schema.SCHEMA_VERSION))
    pending = list(range(v + 1, schema.SCHEMA_VERSION + 1))
    if a.dry_run:
        out.info("Would migrate %s from v%d through %s." % (p, v, ", ".join("v%d" % x for x in pending)))
        return OK
    out.info("backup: %s" % db.backup(p, root, "before-migrate"))
    done = migrate(con)
    con.close()
    out.info("Migrated to v%d (%s)." % (done[-1], ", ".join("v%d" % x for x in done)))
    return OK
