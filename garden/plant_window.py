"""`garden plant window add|edit|delete crop|variety CODE`: add a planting window, or change or remove one (#293).

A window added for the crop serves every variety that borrows the crop's templates; one added for a variety serves
that variety alone, beside its crop's. Shipped windows are never changed in place (rule 4): changing or removing one
hides it, and adding the same window again brings it back. Windows you add are listed as yours in
`garden plant templates`."""
from . import codes, db, paths, plant
from .cli import OK, confirm
from .db import GardenError

TARGET, NAME, HELP = "plant", "window", "add a planting window, or change or remove one, for a crop or a variety"


def add_arguments(parser):
    parser.add_argument("action", choices=("add", "edit", "delete"))
    parser.add_argument("kind", choices=("crop", "variety"),
                        help="crop: every variety of the crop gets it; variety: this variety alone")
    parser.add_argument("code", metavar="CODE", help="the variety's code (s0081: `garden find TEXT`) or its name; "
                                                     "for crop, any variety of the crop, or the crop's own row")
    parser.add_argument("--window", metavar="ANCHOR", required=True,
                        help="LSFyy (last spring frost), FFFyy (first fall frost) or NOWyy, e.g. LSF27")
    parser.add_argument("--start-method", metavar="METHOD", default="direct",
                        help="direct (default), transplant (started indoors), or what is planted: crown, tuber ...")
    parser.add_argument("--offset", type=int, metavar="DAYS", help="days from the anchor (add: default 0)")
    parser.add_argument("--successions", type=int, metavar="N", help="add: how many plantings (default 1)")
    parser.add_argument("--interval", type=int, metavar="DAYS", help="add: days between successions")
    parser.add_argument("--indoor-lead", type=int, metavar="DAYS",
                        help="transplant: days started indoors before going out (default: the variety's)")
    parser.add_argument("--to-window", metavar="ANCHOR", help="edit: move it to this anchor")
    parser.add_argument("--to-start-method", metavar="METHOD", help="edit: change its start method")


def describe(rows):
    """One line per row, as `plant enable` lists them."""
    return ["  %-45s %-14s #%d %s %+d" % (row["species_variety"], row["row_type"], row["planting_number"],
                                         row["anchor"], row["offset_days"]) for row in rows]


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=args.dry_run)
    try:
        variety = codes.resolve_argument(connection, "variety", args.code, out)
        target = plant.window_target(connection, args.kind, variety, paths.crop_reference(data_folder))
        delta = plant.year_delta(connection)
        indoor_lead = args.indoor_lead
        if indoor_lead is None and "transplant" in (args.start_method, args.to_start_method):
            found = connection.execute("SELECT indoor_lead_days FROM varieties WHERE variety = ?", (variety,)).fetchone()
            indoor_lead = plant.number_or_none(found[0]) if found else None

        out.info("%s window %s/%s for %s%s" % (args.action.capitalize(), args.window, args.start_method, target,
                                               " (the crop %s borrows from)" % variety if target != variety else ""))
        if args.dry_run or not confirm(args, out, "%s it" % args.action.capitalize()):
            return OK

        with connection:
            if args.action == "add":
                what, rows = plant.add_window(connection, args.kind, target, args.window, args.offset or 0,
                                              args.start_method, args.successions or 1, args.interval, indoor_lead, delta)
            elif args.action == "delete":
                what, rows = plant.delete_window(connection, target, args.window, args.start_method, delta)
            else:
                what, rows = plant.edit_window(connection, args.kind, target, args.window, args.start_method,
                                               args.to_window, args.offset, args.to_start_method, args.successions,
                                               args.interval, indoor_lead, delta)
            codes.ensure(connection)
    finally:
        connection.close()

    for line in describe(rows):
        out.info(line)
    if args.action == "edit":
        out.info("Changed: the new window is yours; the old one is %s." % what)
        return OK
    out.info({"added": "Added: yours, listed as such in `garden plant templates`.",
              "restored": "Restored: the shipped window you had hidden is back.",
              "deleted": "Deleted: it was yours.",
              "hidden": "Hidden: it is shipped, so it stays in the data; `garden plant window add` of the same "
                        "window brings it back."}[what])
    return OK
