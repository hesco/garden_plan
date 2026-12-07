"""`garden data schema`: print the schema."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'schema', 'print the schema'


def add_arguments(p):
    pass


def run(a, out):
    print("-- garden schema v%d (PRAGMA user_version)" % schema.SCHEMA_VERSION)
    for stmt in schema.ddl().split("\n"):
        print(stmt)
    print()
    print("-- text dump (under the data dir)")
    for name, (path, _, pk, _) in schema.TABLES.items():
        print("-- %-20s %-36s key: %s" % (name, path, ", ".join(pk) if pk else "(whole row)"))
    return OK
