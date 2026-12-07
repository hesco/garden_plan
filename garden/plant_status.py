"""`garden plant status`: record progress: planned, seeded, transplanted, direct-sown, harvesting, done."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'status', 'record progress: planned, seeded, transplanted, direct-sown, harvesting, done'


def add_arguments(p):
    p.add_argument("planting", metavar="PLANTING_ID")
    p.add_argument("--set", required=True, metavar="STATUS")
    p.add_argument("--date", metavar="YYYY-MM-DD", help="planted_date_actual")
    p.add_argument("--row-type", metavar="TYPE", help="only this row of a pair, e.g. 'start indoors'")
    p.add_argument("--number", type=int, metavar="N", help="only this planting_number")


def run(a, out):
    import datetime as dt
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=a.dry_run)
    if a.set in schema.LEGACY_STATUS:
        raise GardenError("'%s' is no longer used: use direct-sown (sown in the bag) or transplanted" % a.set)
    if a.set not in schema.VALID_STATUS and a.set != "none":
        raise GardenError("status must be one of: %s, none" % ", ".join(schema.STATUS_ORDER))
    if a.date:
        try:
            dt.date.fromisoformat(a.date)
        except ValueError:
            raise GardenError("--date must be YYYY-MM-DD")
    where, args = ["planting_id = ?"], [a.planting]
    for col, v in (("row_type", a.row_type), ("planting_number", a.number)):
        if v is not None:
            where.append("%s = ?" % col)
            args.append(v)
    rows = con.execute("SELECT species_variety, row_type, planting_number, status FROM plantings WHERE %s ORDER BY ord"
                       % " AND ".join(where), args).fetchall()
    if not rows:
        raise GardenError("No planting %r%s. `garden plant list` shows planting ids." % (a.planting,
                          " with those filters" if len(where) > 1 else ""))
    st = None if a.set == "none" else a.set
    for r in rows:
        out.info("  %-45s %-14s #%s  status %s -> %s%s" % (r + (st, ", planted %s" % a.date if a.date else "")))
    if a.dry_run:
        return OK
    with con:
        con.execute("UPDATE plantings SET status = ?%s WHERE %s" % (", planted_date_actual = ?" if a.date else "",
                    " AND ".join(where)), [st] + ([a.date] if a.date else []) + args)
    return OK
