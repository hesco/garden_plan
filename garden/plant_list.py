"""`garden plant list`: list plantings (CSV)."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'list', 'list plantings (CSV)'


def add_arguments(p):
    p.add_argument("--enabled", action="store_true")
    p.add_argument("--draft", action="store_true", help="rows with status new")
    p.add_argument("--status", metavar="S")
    p.add_argument("--variety", metavar="VARIETY")


def run(a, out):
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    where, args = [], []
    if a.enabled:
        where.append("COALESCE(bags_to_plant, 0) > 0")
    if a.draft:
        where.append("status = 'new'")
    if a.status:
        where.append("status = ?")
        args.append(a.status)
    if a.variety:
        where.append("(species_variety = ? OR species_variety LIKE ?)")
        args += [a.variety, a.variety + " — %"]
    rows = con.execute("SELECT species_variety, row_type, planting_number, planting_id, bags_to_plant, status, "
                       "planted_date_actual FROM plantings %s ORDER BY ord" % ("WHERE " + " AND ".join(where) if where else ""),
                       args).fetchall()
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["species_variety", "row_type", "n", "planting_id", "bags", "status", "planted"])
    for r in rows:
        w.writerow([textio.fmt(v) for v in r])
    out.info("%d row(s)" % len(rows)) if sys.stdout.isatty() else None
    return OK if rows else NOTHING
