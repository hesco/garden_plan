"""`garden plant status`: record progress: planned, seeded, transplanted, direct-sown, harvesting, done
(plant.set_status)."""
from . import db, plant
from .cli import OK

TARGET, NAME, HELP = 'plant', 'status', 'record progress: planned, seeded, transplanted, direct-sown, harvesting, done'


def add_arguments(p):
    p.add_argument("planting", metavar="PLANTING_ID")
    p.add_argument("--set", required=True, metavar="STATUS")
    p.add_argument("--date", metavar="YYYY-MM-DD", help="planted_date_actual")
    p.add_argument("--row-type", metavar="TYPE", help="only this row of a pair, e.g. 'start indoors'")
    p.add_argument("--number", type=int, metavar="N", help="only this planting_number")


def run(a, out):
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=a.dry_run)
    try:
        _, _, rows = plant.status_rows(connection, a.planting, a.set, a.date, a.row_type, a.number)
        new_status = None if a.set == "none" else a.set
        planted = ", planted %s" % a.date if a.date else ""
        for row in rows:
            out.info("  %-45s %-14s #%s  status %s -> %s%s" % (row + (new_status, planted)))
        if not a.dry_run:
            plant.set_status(connection, a.planting, a.set, a.date, a.row_type, a.number)
    finally:
        connection.close()
    return OK
