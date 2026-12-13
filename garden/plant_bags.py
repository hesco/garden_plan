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


def set_bags(connection, planting_id, bags, planting_number=None):
    """Set bags_to_plant on the planting's rows; returns them as they were. The importable endpoint (API, GUI)."""
    if bags < 0:
        raise GardenError("bags must be 0 or more")
    before = rows_for(connection, planting_id, planting_number)
    where, parameters = "planting_id = ?", [bags, planting_id]
    if planting_number is not None:
        where += " AND planting_number = ?"
        parameters.append(planting_number)
    with connection:
        connection.execute("UPDATE plantings SET bags_to_plant = ? WHERE " + where, parameters)
    return before


def run(args, out):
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
