"""`garden data calculate`: work out the plan's dates, yields, Weekly and Budget in Python, and keep the results.

The results are stored in the database (tables calculated_*) and as text in data/local/calculated/*.csv. They are
calculated again only when the inputs changed (--force: always). `garden data dump` and `garden save` do this too."""
from . import db, model
from .cli import OK, NOTHING

TARGET, NAME, HELP = "data", "calculate", "calculate dates, yields, Weekly and Budget; keep the results"


def add_arguments(parser):
    parser.add_argument("--force", action="store_true", help="calculate even when the inputs did not change")


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=args.dry_run)
    try:
        if args.dry_run:
            current = model.cache.is_current(connection)
            out.info("The stored results are %s." % ("current" if current else "out of date (or missing)"))
            return OK
        outcome = model.update(connection, data_folder, force=args.force)
    finally:
        connection.close()

    if not outcome["calculated"] and not outcome["written"]:
        out.info("The stored results are current; nothing to calculate.")
        return NOTHING
    out.info("Calculated and stored the results." if outcome["calculated"] else "The stored results were current.")
    for path in outcome["written"]:
        out.info("  wrote " + path)
    return OK
