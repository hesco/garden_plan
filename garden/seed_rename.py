"""`garden seed rename OLD NEW`: rename a variety everywhere: varieties, seed costs, market prices, provenance,
local data and plantings ('Old — seed' becomes 'New — seed')."""
from . import db, model, seed
from .cli import OK

TARGET, NAME, HELP = "seed", "rename", "rename a variety everywhere it is used"


def add_arguments(parser):
    parser.add_argument("old_name", metavar="OLD")
    parser.add_argument("new_name", metavar="NEW")


def run(args, out):
    connection = db.connect(db.data_dir(args.data_dir), readonly=args.dry_run)
    try:
        if args.dry_run:
            out.info("Would rename %r to %r." % (args.old_name, args.new_name))
            return OK
        changed = seed.rename_variety(connection, args.old_name, args.new_name)
        model.refresh(connection)
    finally:
        connection.close()
    out.info("Renamed %r to %r: %s." % (args.old_name, args.new_name,
                                         ", ".join("%s %d" % item for item in changed.items() if item[1])))
    return OK
