"""`garden crops alias CROP ALIAS [--replace]`: let another name find a crop (#28).

Written to the garden's crop_reference.json. A variety whose name contains ALIAS (say "Kale 'Lacinato'" for the alias
"lacinato") then borrows CROP's planting templates (`garden plant enable`) and its values for blanks (seed ingest).
CROP is a Varieties row (usually a '(variety TBD)' one) or a generic crop of crop_reference.json."""
from . import codes, crops, db
from .cli import OK

TARGET, NAME, HELP = "crops", "alias", "let varieties with another name borrow a crop's templates and values"


def add_arguments(parser):
    parser.add_argument("crop", metavar="CROP", help="variety name, or its short code (s0028)")
    parser.add_argument("alias", metavar="ALIAS")
    parser.add_argument("--replace", action="store_true", help="point an alias that finds another crop at this one")


def run(a, out):
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=True)
    try:
        a.crop = codes.resolve_argument(connection, "variety", a.crop, out)     # s0028 is ... (#229)
        if a.dry_run:
            import json
            from . import paths
            with open(paths.crop_reference(root), encoding="utf-8") as reference_file:
                target, kind = crops.alias_target(connection, json.load(reference_file), a.crop)
            out.info("Would make %r find %s." % (a.alias, target))
            return OK
        added = crops.add_alias(connection, root, a.crop, a.alias, replace=a.replace)
    finally:
        connection.close()
    out.info("%r now finds %s (%s)." % (added["alias"], added["target"], added["file"]))
    if added["replaced"]:
        out.info("  it used to find %s" % added["replaced"])
    return OK
