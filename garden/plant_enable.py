"""`garden plant enable`: add a variety's plantings from the planting templates."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check, codes  # noqa: F401
from .db import GardenError  # noqa: F401
from . import paths
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'enable', "add a variety's plantings from the planting templates"


def add_arguments(p):
    p.add_argument("variety", metavar="VARIETY", help="a name from the varieties table, e.g. \"Arugula 'Wild Rocket'\", "
                                                     "or its code (s104: `garden find TEXT` shows them)")
    p.add_argument("--window", metavar="ANCHOR", help="e.g. LSF27 or FFF27")
    p.add_argument("--start-method", metavar="METHOD", help="direct, transplant, ... (when a window has several)")
    p.add_argument("--successions", type=int, metavar="N")
    p.add_argument("--interval", type=int, metavar="DAYS")
    p.add_argument("--bags", type=float, metavar="N", help="pre-commit growing units (default 0)")


def choose_window(a, out, plant, crop, wins, keys):
    """The one window left, or the gardener's pick from the list (the first when nobody is at the terminal)."""
    if len(keys) == 1 or a.window or a.yes or not sys.stdin.isatty():
        return keys[0]
    out.info("Windows for %s:" % crop)
    for number, key in enumerate(keys, 1):
        out.info("  %d) %s" % (number, plant.window_label(key, wins[key])))
    number = ask(a, "Window", 1, int)
    if not 1 <= number <= len(keys):
        raise GardenError("window %d is not listed" % number)
    return keys[number - 1]


def run(a, out):
    from . import plant
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=a.dry_run)
    a.variety = codes.resolve_argument(con, "variety", a.variety, out)
    crop, how = plant.resolve(con, a.variety, paths.crop_reference(root))
    if crop != a.variety:
        out.info("%s has no planting templates of its own; using the %s." % (a.variety, how))
    delta = plant.year_delta(con)
    if delta:
        out.detail("Templates are written for another year; anchors moved by %+d year(s)." % delta)
    wins = plant.windows_for_variety(con, a.variety, crop, delta)
    if wins and all(plant.is_estimated(rows) for rows in wins.values()):
        out.info("! %s: no planting templates for its crop, so its windows are ESTIMATED from its values "
                 "(frost tolerance, indoor lead time, days to harvest). Check the dates against the seed packet." % a.variety)
    if not wins:
        raise GardenError("%s has no planting templates and no values to estimate windows from. "
                          "See `garden plant templates` for the crops that have them." % a.variety)
    choices = {choice["window"]: choice for choice in plant.template_choices(con, plant.growing_preferences(root), delta)
               if choice["crop"] == crop}
    for reason in sorted({reason for choice in choices.values() for reason in choice["reasons"]}):
        out.info("Note: %s; enabling it as you asked." % reason)
    your_way_first = {window: wins[window]
                      for window in sorted(wins, key=lambda window: not choices.get(window, {}).get("preferred", True))}
    keys = plant.matching_windows(your_way_first, a.window, a.start_method)
    key = choose_window(a, out, plant, crop, wins, keys)
    for warning in choices.get(key, {}).get("warnings", []):
        out.info("  ! " + warning)
    n0, iv0 = plant.defaults(wins[key])
    n = a.successions if a.successions is not None else ask(a, "Successions", n0, int)
    iv = a.interval if a.interval is not None else (ask(a, "Interval days", iv0 or 14, int) if n > 1 else iv0)
    new, add = plant.enable_plan(con, a.variety, crop, key, wins[key], n, iv, a.bags)
    for r in new:
        mark = "+" if r in add else "="
        out.info("  %s %-45s %-14s #%d %s %+d" % (mark, r["species_variety"], r["row_type"], r["planting_number"],
                                                 r["anchor"], r["offset_days"]))
    if not add:
        out.info("Nothing to add: these plantings are already in the plan (=).")
        return NOTHING
    out.info("%s %d row(s) (bags %s, status \"new\")%s." % ("Would add" if a.dry_run else "Adding", len(add), a.bags or 0,
             "; %d already present" % (len(new) - len(add)) if len(new) != len(add) else ""))
    if a.dry_run:
        return OK
    out.detail("backup: %s" % db.backup(db.db_path(root), root, "before-enable"))
    with con:
        plant.insert_rows(con, a.variety, crop, add)
    if plant.growing_preferences(root)["medium"] == "ground":
        out.info("Next: `garden sheet build`, set bags_to_plant (plantings, for in-ground beds) in the highlighted "
                 "rows, `garden sheet pull`.")
    else:
        out.info("Next: `garden sheet build`, set bags_to_plant in the highlighted rows, `garden sheet pull`.")
    return OK
