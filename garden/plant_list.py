"""`garden plant list`: list plantings (CSV).

--dates adds the calculated dates (garden.model): when the action happens, when the planting goes into its bag, and
its harvest window; and, after the code, how late a planting not yet done is (#289), with advice on stderr."""
import csv
import datetime
import sys

from . import codes, db, lateness, model, textio
from .cli import OK, NOTHING
from .db import GardenError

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
                        help="add the calculated dates: " + ", ".join(DATE_COLUMNS) + "; and late, for a planting "
                             "not yet done whose date has passed")
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="with --dates: as if today were this date")


def list_plantings(connection, enabled=False, draft=False, status=None, variety=None, dates=False, today=None):
    """[dict] of plantings in plan order, filtered; with dates=True also the calculated dates (stored results are
    brought up to date first, so the connection must be writable), and "lateness": a lateness.Lateness, or None
    when the planting isn't late (#289)."""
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
        calculated_rows = model.cache.read(connection, "plantings")
        calculated = {tuple(row[key] for key in PLANTING_KEY): row for row in calculated_rows}
        late = late_by_key(connection, calculated, today)
        for planting in plantings:
            key = tuple(planting[key] for key in PLANTING_KEY)
            row = calculated.get(key, {})
            for column in DATE_COLUMNS:
                planting[column] = row.get(column)
            planting["lateness"] = late.get(key)
    return plantings


def late_by_key(connection, calculated, today):
    """{planting key: Lateness} for the plan's late plantings, judged against every planting in the plan (so the
    next window can be another of the variety's plantings, enabled or not)."""
    cursor = connection.execute("SELECT * FROM plantings ORDER BY ord")
    names = [column[0] for column in cursor.description]
    every_planting = [dict(zip(names, values)) for values in cursor]
    calculated_rows = [calculated.get(tuple(planting[key] for key in PLANTING_KEY), {}) for planting in every_planting]

    late = {}
    for found in lateness.plan_lateness(every_planting, calculated_rows, today, enabled_only=False):
        for planting, row in zip(every_planting, calculated_rows):
            if planting["planting_id"] == found.planting_id and planting["row_type"] == found.row_type:
                late.setdefault(tuple(planting[key] for key in PLANTING_KEY), found)
    return late


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder)
    try:
        args.variety = codes.resolve(connection, "variety", args.variety)
        today = parse_date(args.date)
        plantings = list_plantings(connection, args.enabled, args.draft, args.status, args.variety, args.dates, today)
        codes.ensure(connection)
        planting_codes = codes.codes_by_name(connection, "planting")
    finally:
        connection.close()

    # each planting's short code comes after the columns scripts already read (#229); lateness after it (#289)
    headings = [heading for heading, _ in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else []) + ["code"]
    headings += ["late"] if args.dates else []
    columns = [column for _, column in BASE_COLUMNS] + (DATE_COLUMNS if args.dates else [])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(headings)
    for planting in plantings:
        row = [textio.fmt(planting[column]) for column in columns] + [planting_codes.get(planting["planting_id"], "")]
        if args.dates:
            row.append(planting["lateness"].label() if planting["lateness"] else "")
        writer.writerow(row)

    if sys.stdout.isatty():
        out.info("%d row(s)" % len(plantings))
    if args.dates:
        warn_late(plantings, planting_codes, out)
    return OK if plantings else NOTHING


def parse_date(text):
    """--date as a date; today when it isn't given."""
    if not text:
        return datetime.date.today()
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise GardenError("--date %s: give a date as YYYY-MM-DD" % text)


def warn_late(plantings, planting_codes, out):
    """Each late planting once, on stderr so the CSV stays clean: what it costs and what can still be done, in the
    warn style, or the fail style when very late; then the caveat on cover (#289)."""
    shown = set()
    for planting in plantings:
        late = planting.get("lateness")
        if late is None or (late.planting_id, late.row_type) in shown:
            continue
        shown.add((late.planting_id, late.row_type))

        code = planting_codes.get(late.planting_id, "")
        first, then = lateness.advice(late)
        out.note("fail" if late.is_red else "warn", "WARN %s %s, %s on %s: %s" % (code, late.variety, late.row_type,
                                                                                late.due_date, first))
        out.note(None, "     %s" % then)

    if shown:
        for line in lateness.caveat_lines():
            out.note(None, line)
