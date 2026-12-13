"""`garden crops set CROP FIELD VALUE [--source TEXT]`: change one value of a variety (#28).

The value's provenance becomes "user", with --source (a packet, a catalogue page, your own records) or a note to add
one, the same as an edit pulled from the workbook. An empty VALUE ("") clears the field. CROP may also be a generic
crop of crop_reference.json (`garden crops show` does not list those; see Usage.md 5.5): the value is changed there,
for the varieties that inherit from it later (#41)."""
from . import codes, crops, db
from .cli import OK

TARGET, NAME, HELP = "crops", "set", "change one value of a variety (provenance: user)"


def add_arguments(parser):
    parser.add_argument("crop", metavar="CROP", help="variety name, or its short code (s0028)")
    parser.add_argument("field", metavar="FIELD")
    parser.add_argument("value", metavar="VALUE")
    parser.add_argument("--source", metavar="TEXT", help="where the value comes from (packet, page, your records)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    connection = db.connect(root)
    try:
        a.crop = codes.resolve_argument(connection, "variety", a.crop, out)     # s0028 is ... (#229)
        change = crops.set_value(connection, a.crop, a.field, a.value, source=a.source,
                                 data_folder=None if a.dry_run else root)
        if a.dry_run:
            connection.rollback()
        else:
            connection.commit()
    finally:
        connection.close()
    verb = "Would set" if a.dry_run else "Set"
    out.info("%s %s %s: %r -> %r (provenance %s)." % (verb, change["variety"], change["field"], change["old"],
                                                      change["new"], change["provenance"] or "cleared"))
    if change["source"]:
        out.info("  source: " + change["source"])
    if change["where"] != "varieties":
        out.info("  in " + change["where"])
    if not a.dry_run:
        out.info("Next: `garden sheet build` to see it in the workbook; `garden save` to keep it.")
    return OK
