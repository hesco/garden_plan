"""`garden plant list`: list plantings (CSV).

--dates adds the calculated dates (garden.model): when the action happens, when the planting goes into its bag, and
its harvest window."""
import csv
import sys

from . import codes, db, model, textio
from .cli import OK, NOTHING

TARGET, NAME, HELP = "plant", "list", "list plantings (CSV)"

BASE_COLUMNS = [            # (heading, plantings column)
    ("species_variety", "species_variety"),
    ("row_type", "row_type"),
    ("n", "planting_number"),
    ("planting_id", "planting_id"),
    ("bags", "bags_to_plant"),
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

    if dates:
        model.refresh(connection)
        calculated = {tuple(row[key] for key in PLANTING_KEY): row for row in model.cache.read(connection, "plantings")}
        for planting in plantings:
            row = calculated.get(tuple(planting[key] for key in PLANTING_KEY), {})
            for column in DATE_COLUMNS:
                planting[column] = row.get(column)
            # the bag size it grows in, for the window's Bags cell ("3 x 10g"); not a CSV column
            planting["bag_size_gal"] = row.get("bag_size_preferred_gal")
    return plantings


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder)
    try:
        args.variety = codes.resolve(connection, "variety", args.variety)
        plantings = list_plantings(connection, args.enabled, args.draft, args.status, args.variety, args.dates)
        codes.ensure(connection)
        planting_codes = codes.codes_by_name(connection, "planting")
    finally:
        connection.close()

    # each planting's short code goes last (#229), so the columns before it stay where scripts expect them
    headings = [heading for heading, _ in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else []) + ["code"]
    columns = [column for _, column in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else [])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(headings)
    for planting in plantings:
        writer.writerow([textio.fmt(planting[column]) for column in columns]
                        + [planting_codes.get(planting["planting_id"], "")])

    if sys.stdout.isatty():
        out.info("%d row(s)" % len(plantings))
    return OK if plantings else NOTHING
