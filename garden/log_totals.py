"""`garden log totals`: what you've harvested, added up by variety, planting, species or season (#154).

Weights in any unit are added up in grams and shown in pounds too; counts (heads, fruits) are added up per unit.
Corrections replace the entries they supersede; retracted entries don't count."""
import json

from . import db, journal
from .cli import NOTHING, OK

TARGET, NAME, HELP = "log", "totals", "harvests added up: by variety, planting, species or season"


def add_arguments(p):
    p.add_argument("--by", choices=["variety", "planting", "species", "season"], default="variety",
                   help="how to group them (default: variety)")
    p.add_argument("--since", metavar="YYYY-MM-DD")
    p.add_argument("--until", metavar="YYYY-MM-DD")
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        totals = journal.harvest_totals(connection, a.by, a.since, a.until)
    finally:
        connection.close()
    if a.json:
        print(json.dumps(totals, indent=2))
        return OK if totals else NOTHING
    if not totals:
        out.info("No harvests logged yet. Add one: garden log harvest 1.2 lb --variety VARIETY")
        return NOTHING
    width = max(len(str(total["key"])) for total in totals)
    for total in totals:
        out.info("%-*s  %-28s %d harvest%s" % (width, total["key"], amounts(total), total["entries"],
                                                "" if total["entries"] == 1 else "s"))
    return OK


def amounts(total):
    """"1.88 lb (850.5 g)", "3 heads", both, or "(no amount)" for harvests logged without one."""
    parts = []
    if total["grams"]:
        parts.append("%.2f lb (%s g)" % (total["pounds"], total["grams"]))
    parts.extend("%s %s" % (count, unit) for unit, count in sorted(total["counts"].items()))
    return ", ".join(parts) or "(no amount)"
