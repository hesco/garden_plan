"""`garden crops show CROP [FIELD ...]`: one variety's values, each with its provenance and source (#28); with
FIELDs, only those (`garden crops show kale dwarf days_to_harvest`)."""
from . import codes, crops, db
from .cli import OK

TARGET, NAME, HELP = "crops", "show", "one variety's values and their sources, or only the fields named"


def add_arguments(parser):
    parser.add_argument("crop", metavar="CROP", nargs="+",
                        help="any words of its name, in any order and any case (\"henry good\"), or its short code "
                             "(s0028); then, optionally, field names (days_to_harvest ...) to show only those")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        codes.ensure(connection)                 # so the variety shows its code (#229), yours included
        connection.commit()
        words, fields = crops.split_fields(connection, a.crop)
        crop = codes.resolve_argument(connection, "variety", " ".join(words), out)     # s0028 is ... (#229)
        shown = crops.show_variety(connection, crop, fields=fields)
    finally:
        connection.close()
    out.info("%s  %s  (%s; %d planting row(s))" % (shown["code"], shown["variety"],
                                                   "enabled" if shown["enabled"] else "not enabled",
                                                   shown["plantings"]))
    for field in shown["fields"]:
        value = "" if field["value"] is None else field["value"]
        out.info("  %-24s %-28s %s" % (field["field"], str(value)[:28], field["provenance"] or ""))
        if field["source"]:
            out.detail("  %-24s   source: %s" % ("", field["source"]))
    if not fields:
        out.info("(-v shows each value's source; name fields after the variety to show only those)")
    return OK
