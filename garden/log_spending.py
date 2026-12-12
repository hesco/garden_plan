"""`garden log spending`: what you've spent on the garden, added up by category (seed, plants, soil, amendments,
containers, tools, supplies, water, other), vendor or month, from `garden log purchase` entries (#154)."""
import json

from . import db, journal
from .cli import NOTHING, OK

TARGET, NAME, HELP = "log", "spending", "purchases added up: by category, vendor or month"


def add_arguments(p):
    p.add_argument("--by", choices=["category", "vendor", "month"], default="category",
                   help="how to group them (default: category)")
    p.add_argument("--since", metavar="YYYY-MM-DD")
    p.add_argument("--until", metavar="YYYY-MM-DD")
    p.add_argument("--json", action="store_true", help="as JSON")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        totals = journal.spending_totals(connection, a.by, a.since, a.until)
    finally:
        connection.close()
    if a.json:
        print(json.dumps(totals, indent=2))
        return OK if totals else NOTHING
    if not totals:
        out.info('No purchases logged yet. Add one: garden log purchase "15 gal grow bags" 4 each --category containers '
                 '--cost 23.96')
        return NOTHING
    width = max(len(str(total["key"])) for total in totals)
    for total in totals:
        out.info("%-*s  $%9.2f   %d purchase%s" % (width, total["key"], total["cost_usd"], total["purchases"],
                                                  "" if total["purchases"] == 1 else "s"))
    out.info("%-*s  $%9.2f" % (width, "total", sum(total["cost_usd"] for total in totals)))
    return OK
