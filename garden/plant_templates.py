"""`garden plant templates`: planting templates, per crop."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from . import paths
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'templates', 'planting templates, per crop'


def add_arguments(p):
    p.add_argument("crop", metavar="CROP", nargs="?")


def run(a, out):
    from . import plant
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    if not a.crop:
        for crop, n in con.execute("SELECT crop, COUNT(*) FROM planting_templates GROUP BY crop ORDER BY MIN(ord)"):
            wins = plant.windows(con, crop, plant.year_delta(con))
            print("%-48s %3d row(s): %s" % (crop, n, ", ".join("%s/%s" % k for k in wins)))
        return OK
    crop = a.crop
    if not con.execute("SELECT 1 FROM planting_templates WHERE crop = ?", (crop,)).fetchone():
        crop, how = plant.resolve(con, a.crop, paths.crop_reference(root))
        out.info("%s: using the %s." % (a.crop, how))
    delta = plant.year_delta(con)
    for k, rows in plant.windows(con, crop, delta).items():
        n, iv = plant.defaults(rows)
        print("%s   (default successions %d, interval %s)" % (plant.window_label(k, rows), n, iv))
        for r in rows:
            print("    #%s %-14s %-38s offset %+d" % (r["planting_number"], r["row_type"], "|".join(plant.shift_anchor(p, delta) for p in r["planting_id"].split("|")), r["offset_days"] or 0))
    return OK
