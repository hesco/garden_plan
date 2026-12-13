"""`garden crops show CROP`: one variety's values, each with its provenance and source (#28)."""
from . import codes, crops, db
from .cli import OK

TARGET, NAME, HELP = "crops", "show", "one variety's values and their sources"


def add_arguments(parser):
    parser.add_argument("crop", metavar="CROP", nargs="+", help="any words of its name, in any order and any case (\"henry good\"), or its short code (s0028)")


def run(a, out):
    a.crop = " ".join(a.crop)              # garden crops show king good: the words, unquoted
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        a.crop = codes.resolve_argument(connection, "variety", a.crop, out)     # s0028 is ... (#229)
        shown = crops.show_variety(connection, a.crop)
    finally:
        connection.close()
    out.info("%s  (%s; %d planting row(s))" % (shown["variety"], "enabled" if shown["enabled"] else "not enabled",
                                                shown["plantings"]))
    for field in shown["fields"]:
        value = "" if field["value"] is None else field["value"]
        out.info("  %-24s %-28s %s" % (field["field"], str(value)[:28], field["provenance"] or ""))
        if field["source"]:
            out.detail("  %-24s   source: %s" % ("", field["source"]))
    out.info("(-v shows each value's source)")
    return OK
