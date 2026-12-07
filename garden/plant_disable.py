"""`garden plant disable`: set a variety's rows to 0 bags (dry run without --yes)."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'disable', "set a variety's rows to 0 bags (dry run without --yes)"


def add_arguments(p):
    p.add_argument("variety", metavar="VARIETY")


def variety_rows(con, variety):
    return con.execute("SELECT COUNT(*) FROM plantings WHERE species_variety = ? OR species_variety LIKE ?",
                       (variety, variety + " — %")).fetchone()[0]


def run(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=not a.yes)
    where = "(species_variety = ? OR species_variety LIKE ?) AND COALESCE(bags_to_plant, 0) <> 0"
    args = (a.variety, a.variety + " — %")
    rows = con.execute("SELECT species_variety, row_type, planting_number, planting_id, bags_to_plant FROM plantings "
                       "WHERE " + where + " ORDER BY ord", args).fetchall()
    if not variety_rows(con, a.variety):
        raise GardenError("No plantings for %r." % a.variety)
    for r in rows:
        out.info("  %-45s %-14s #%s %s bags %s -> 0" % r)
    if not rows:
        out.info("Nothing to do: no enabled rows for %s." % a.variety)
        return NOTHING
    if not a.yes or a.dry_run:
        out.info("Dry run: pass --yes to set %d row(s) to 0 bags." % len(rows))
        return OK
    out.detail("backup: %s" % db.backup(db.db_path(root), root, "before-disable"))
    with con:
        con.execute("UPDATE plantings SET bags_to_plant = 0 WHERE " + where, args)
    out.info("Disabled %d row(s)." % len(rows))
    return OK
