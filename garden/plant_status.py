"""`garden plant status`: record progress: planned, seeded, transplanted, direct-sown, harvesting, done
(plant.set_status)."""
from . import codes, db, identity, journal, plant
from .cli import OK

TARGET, NAME, HELP = 'plant', 'status', 'record progress: planned, seeded, transplanted, direct-sown, harvesting, done'


def add_arguments(p):
    p.add_argument("planting", metavar="PLANTING_ID", help="its planting_id, or its code (garden find TEXT)")
    p.add_argument("--set", required=True, metavar="STATUS")
    p.add_argument("--date", metavar="YYYY-MM-DD", help="planted_date_actual")
    p.add_argument("--row-type", metavar="TYPE", help="only this row of a pair, e.g. 'start indoors'")
    p.add_argument("--number", type=int, metavar="N", help="only this planting_number")


def run(a, out):
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=a.dry_run)
    try:
        a.planting = codes.resolve_argument(connection, "planting", a.planting, out)
        _, _, rows = plant.status_rows(connection, a.planting, a.set, a.date, a.row_type, a.number)
        new_status = None if a.set == "none" else a.set
        planted = ", planted %s" % a.date if a.date else ""
        for row in rows:
            out.info("  %-45s %-14s #%s  status %s -> %s%s" % (row + (new_status, planted)))
        if not a.dry_run:
            plant.set_status(connection, a.planting, a.set, a.date, a.row_type, a.number)
            logged = log_the_step(connection, a.planting, a.set, a.date)
            if logged:
                out.info("  logged %s (garden log list)   (id %s)" % (logged["entry_type"], logged["id"][:8]))
    finally:
        connection.close()
    return OK


def log_the_step(connection, planting_id, status, date):
    """Seeded, direct-sown and transplanted are steps in the garden log too (#154): one dated entry, so the log
    holds what was done and when even after the status moves on. Other statuses only change the plan."""
    entry_type = journal.ENTRY_TYPE_OF_STATUS.get(status)
    if not entry_type:
        return None
    return journal.record(connection, entry_type, {"planting": planting_id}, happened_on=date,
                          recorded_by=identity.default_name(), move_plan=False)
