"""`garden crops list [--enabled] [--missing FIELD]`: the varieties and where their values come from (#28).

Each line counts the variety's values by provenance: researched, estimated (inherited, unverified), user (you set
it) and unsourced. --missing FIELD lists the varieties whose FIELD is blank or still estimated: the research to-do
list."""
from . import codes, crops, db
from .cli import OK, NOTHING

TARGET, NAME, HELP = "crops", "list", "the varieties, with where their values come from"


def add_arguments(parser):
    parser.add_argument("--enabled", action="store_true", help="only varieties with a planting enabled")
    parser.add_argument("--missing", metavar="FIELD", help="only those whose FIELD is blank or still estimated")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        codes.ensure(connection)                 # so every variety shows a code (#229), yours included
        connection.commit()
        listed = crops.list_varieties(connection, enabled_only=a.enabled, missing=a.missing)
    finally:
        connection.close()
    if not listed:
        out.info("No varieties match.")
        return NOTHING

    if a.missing:
        out.info("%-6s %-46s %-12s %s" % ("code", "variety", a.missing[:12], "provenance"))
        for item in listed:
            value = "" if item["value"] is None else item["value"]
            out.info("%-6s %-46s %-12s %s" % (item["code"], item["variety"][:46], str(value)[:12],
                                              item["provenance"] or "blank"))
    else:
        out.info("%-6s %-46s %-3s %10s %9s %4s %9s" % ("code", "variety", "on", "researched", "estimated", "user",
                                                       "unsourced"))
        for item in listed:
            out.info("%-6s %-46s %-3s %10d %9d %4d %9d" % (item["code"], item["variety"][:46],
                                                           "yes" if item["enabled"] else "",
                                                     item["researched"], item["estimated"], item["user"],
                                                     item["unsourced"]))
    out.info("%d variet%s." % (len(listed), "y" if len(listed) == 1 else "ies"))
    return OK
