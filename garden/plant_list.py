"""`garden plant list`: list plantings (CSV).

--dates adds the calculated dates (garden.model): when the action happens, when the planting goes into its bag, and
its harvest window."""
import csv
import sys

from . import db, model, textio
from .model import units
from .cli import OK, NOTHING

TARGET, NAME, HELP = "plant", "list", "list plantings (CSV)"

BASE_COLUMNS = [            # (heading, plantings column)
    ("species_variety", "species_variety"),
    ("row_type", "row_type"),
    ("n", "planting_number"),
    ("planting_id", "planting_id"),
    ("bags", "bags_to_plant"),         # the amount, in `unit` (#7); renamed `amount` in #7 step 2
    ("unit", "unit"),
    ("status", "status"),
    ("planted", "planted_date_actual"),
]
DATE_COLUMNS = ["action_date", "in_bag_date", "first_harvest_date", "harvest_window_end"]
PLANTING_KEY = ("species_variety", "planting_id", "row_type", "planting_number")


def add_arguments(parser):
    parser.add_argument("--enabled", action="store_true", help="rows with bags above 0")
    parser.add_argument("--draft", action="store_true", help="rows with status new")
    parser.add_argument("--status", metavar="S")
    parser.add_argument("--variety", metavar="VARIETY")
    parser.add_argument("--dates", action="store_true",
                        help="add the calculated dates: " + ", ".join(DATE_COLUMNS))


def list_plantings(connection, enabled=False, draft=False, status=None, variety=None, dates=False):
    """[dict] of plantings in plan order, filtered; with dates=True also the calculated dates (stored results are
    brought up to date first, so the connection must be writable)."""
    conditions, parameters = [], []
    if enabled:
        conditions.append("COALESCE(bags_to_plant, 0) > 0")
    if draft:
        conditions.append("status = 'new'")
    if status:
        conditions.append("status = ?")
        parameters.append(status)
    if variety:
        conditions.append("(species_variety = ? OR species_variety LIKE ?)")
        parameters += [variety, variety + " — %"]

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    cursor = connection.execute("SELECT * FROM plantings %s ORDER BY ord" % where, parameters)
    names = [column[0] for column in cursor.description]
    plantings = [dict(zip(names, values)) for values in cursor]
    for planting in plantings:
        planting["unit"] = units.unit_of(planting)          # blank (a garden from before #7) reads as bag

    if dates:
        model.refresh(connection)
        calculated = {tuple(row[key] for key in PLANTING_KEY): row for row in model.cache.read(connection, "plantings")}
        for planting in plantings:
            row = calculated.get(tuple(planting[key] for key in PLANTING_KEY), {})
            for column in DATE_COLUMNS:
                planting[column] = row.get(column)
    return plantings


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=not args.dates)
    try:
        plantings = list_plantings(connection, args.enabled, args.draft, args.status, args.variety, args.dates)
    finally:
        connection.close()

    headings = [heading for heading, _ in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else [])
    columns = [column for _, column in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else [])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(headings)
    for planting in plantings:
        writer.writerow([textio.fmt(planting[column]) for column in columns])

    if sys.stdout.isatty():
        out.info("%d row(s)" % len(plantings))
    return OK if plantings else NOTHING
