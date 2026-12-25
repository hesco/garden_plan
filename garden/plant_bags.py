"""`garden plant bags PLANTING_ID N [--number N]`: set how many bags a planting already in your plan gets (#119).

`plant enable` adds a variety's plantings; this changes one that is already there, such as a disabled planting that
would fill a hungry gap (`garden plant gaps`). Both rows of a start-indoors + transplant pair get the same number, as
the workbook's pair auto-balance does. 0 disables it again (rule 3)."""
from . import codes, db
from .cli import OK, confirm
from .db import GardenError

TARGET, NAME, HELP = "plant", "bags", "set the bags of a planting already in the plan (0 disables it)"


def add_arguments(parser):
    parser.add_argument("planting", metavar="PLANTING_ID", help="its planting_id, or its code (garden find TEXT)")
    parser.add_argument("bags", type=float, metavar="N")
    parser.add_argument("--number", type=int, metavar="N", help="only this planting_number (a succession)")


def rows_for(connection, planting_id, planting_number=None):
    """(species_variety, row_type, planting_number, bags_to_plant) of the planting's rows, both halves of a pair."""
    where, parameters = "planting_id = ?", [planting_id]
    if planting_number is not None:
        where += " AND planting_number = ?"
        parameters.append(planting_number)
    rows = connection.execute("SELECT species_variety, row_type, planting_number, bags_to_plant FROM plantings WHERE "
                              + where + " ORDER BY ord", parameters).fetchall()
    if not rows:
        raise GardenError("No planting %r%s. `garden plant list` and `garden plant gaps` show planting ids."
                          % (planting_id, " number %s" % planting_number if planting_number is not None else ""))
    return rows


def whole_bags(bags, planting_id=None):
    """Bags are whole: 0, 1, 2 ... The forms take whole numbers only (#554; @hesco, in chat, 2026-12-24 15:44); the
    API and `garden plant bags` say so plainly when sent 1.5, rather than store half a bag."""
    which = " (%s)" % planting_id if planting_id else ""
    try:
        number = float(bags)
    except (TypeError, ValueError):
        raise GardenError("bags must be a whole number%s: %r" % (which, bags))
    if number < 0:
        raise GardenError("bags must be 0 or more%s: %g" % (which, number))
    if not number.is_integer():
        raise GardenError("bags are whole: %g or %g%s, not %g" % (int(number), int(number) + 1, which, number))
    return int(number)


def set_bags(connection, planting_id, bags, planting_number=None):
    """Set bags_to_plant on the planting's rows; returns them as they were. The importable endpoint (API, GUI)."""
    bags = whole_bags(bags)
    before = rows_for(connection, planting_id, planting_number)
    where, parameters = "planting_id = ?", [bags, planting_id]
    if planting_number is not None:
        where += " AND planting_number = ?"
        parameters.append(planting_number)
    with connection:
        connection.execute("UPDATE plantings SET bags_to_plant = ? WHERE " + where, parameters)
        update_status_for_bags(connection, bags, where, parameters[1:])
    return before


def update_status_for_bags(connection, bags, where, parameters):
    """Bags added make a planting 'planned', bags set to 0 make a 'planned' one 'new' again; a planting further
    along (seeded, transplanted, harvesting, done) keeps its status (@hesco, in chat, 2026-12-24 21:42: "Adding one or
    more bags to the plan, should update its status to 'planned'")."""
    if bags > 0:
        connection.execute("UPDATE plantings SET status = 'planned' WHERE (" + where + ") AND (status IS NULL OR "
                           "status IN ('', 'none', 'new'))", parameters)
    else:
        connection.execute("UPDATE plantings SET status = 'new' WHERE (" + where + ") AND status = 'planned'",
                           parameters)


def set_many(connection, changes):
    """Set the bags of several plantings already in the plan, one after another on this one connection, so no two
    writes meet (#354: Add all these bags). changes: [(planting_id, bags)]; a planting named twice gets its last
    value. Returns [(planting_id, rows as they were)]. Every value is checked before any is written."""
    wanted = {}
    for planting_id, bags in changes:
        bags = whole_bags(bags, planting_id)
        if not rows_for(connection, planting_id, None):
            raise GardenError("%s isn't in the plan" % planting_id)
        wanted[planting_id] = bags

    return [(planting_id, set_bags(connection, planting_id, bags)) for planting_id, bags in wanted.items()]


def add_from_window(connection, crop_reference, planting_id, variety, bags):
    """Put a planting that isn't in the plan into it, from its variety's planting window, with these bags: the finder
    lists every window's plantings, and setting bags on one not yet planned adds it (@hesco, in chat, 2026-12-21 16:53;
    rule 9). Returns the rows added; GardenError when the variety has no window making that planting."""
    from . import plant

    if not variety:
        raise GardenError("%s isn't in the plan yet: say which variety, and garden adds it from that variety's planting "
                          "windows" % planting_id)

    # the finder labels a planting's variety as the plan's rows do ("Summer squash (bush, variety TBD) — seed")
    variety = variety.split(" — ")[0].strip()
    crop, _ = plant.resolve(connection, variety, crop_reference)
    windows = plant.windows_for_variety(connection, variety, crop, plant.year_delta(connection))
    for window_key, window_rows in windows.items():
        successions, interval = plant.defaults(window_rows)
        planned, new_rows = plant.enable_plan(connection, variety, crop, window_key, window_rows, successions,
                                              interval or 14, bags)
        wanted = [row for row in new_rows if row["planting_id"] == planting_id]
        if wanted:
            with connection:
                plant.insert_rows(connection, variety, crop, wanted)
            return wanted

    raise GardenError("%s has no planting window that makes %s" % (variety, planting_id))


def variety_plantings(connection, crop_reference, variety):
    """The plantings recommended for a variety, one per planting_id, in its windows' order: each with its code (once
    it has one), when it goes in, in words, and its bags in the plan (#353: the finder's Add opens these)."""
    from . import codes, plant

    crop, _ = plant.resolve(connection, variety, crop_reference)
    windows = plant.windows_for_variety(connection, variety, crop, plant.year_delta(connection))
    code_of_planting = codes.codes_by_name(connection, "planting")
    code_of_variety = codes.codes_by_name(connection, "variety")

    plantings, seen = [], set()
    for window_key, window_rows in windows.items():
        successions, interval = plant.defaults(window_rows)
        planned, _ = plant.enable_plan(connection, variety, crop, window_key, window_rows, successions,
                                       interval or 14, 0)
        for row in planned:
            if row["planting_id"] in seen:
                continue
            seen.add(row["planting_id"])
            plantings.append(planting_line(connection, row["planting_id"], variety, code_of_planting))

    return {"variety": variety, "variety_code": code_of_variety.get(variety), "crop": crop, "plantings": plantings}


def planting_line(connection, planting_id, variety, code_of_planting):
    """One of variety_plantings' lines: the planting's code, its words, and its bags for this variety."""
    from . import plant

    bags = connection.execute("SELECT MAX(bags_to_plant) FROM plantings WHERE planting_id = ? "
                              "AND (species_variety = ? OR species_variety LIKE ?)",
                              (planting_id, variety, variety + " — %")).fetchone()[0]
    return {"planting_id": planting_id, "code": code_of_planting.get(planting_id),
            "words": plant.planting_words(planting_id), "bags": bags or 0, "in_plan": bool(bags)}


def run(args, out):
    args.bags = whole_bags(args.bags)
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=args.dry_run)
    try:
        args.planting = codes.resolve_argument(connection, "planting", args.planting, out)
        for variety, row_type, number, bags in rows_for(connection, args.planting, args.number):
            out.info("  %-45s %-14s #%s  bags %s -> %g" % (variety, row_type, number, bags or 0, args.bags))
        if args.dry_run or not confirm(args, out, "Set these bags"):
            return OK
        set_bags(connection, args.planting, args.bags, args.number)
    finally:
        connection.close()
    out.info("Saved. `garden plant gaps` and `garden shop` show the effect.")
    return OK
