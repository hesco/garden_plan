"""`garden log list`: the garden log, oldest first, filtered by date, type, variety or planting (#154).

Entries since corrected or retracted are left out (--all shows them, marked). Each line ends with the entry's id
(its first 8 characters are enough for `garden log show`, `retract` and `--supersedes`)."""
import json

from . import db, journal
from .cli import NOTHING, OK
from .log_entry import describe_entry

TARGET, NAME, HELP = "log", "list", "the log, oldest first: by date, type, variety or planting"


def add_arguments(p):
    p.add_argument("--since", metavar="YYYY-MM-DD", help="from this date")
    p.add_argument("--until", metavar="YYYY-MM-DD", help="up to this date")
    p.add_argument("--type", dest="entry_type", metavar="TYPE", help="one entry type (garden log types lists them)")
    p.add_argument("--variety", help="one variety")
    p.add_argument("--planting", metavar="PLANTING_ID", help="one planting")
    p.add_argument("--next-season", action="store_true", help="only the notes kept for next season")
    p.add_argument("--all", action="store_true", help="also the entries since corrected or retracted")
    p.add_argument("--json", action="store_true", help="the entries as JSON, with their related rows")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        found = journal.entries(connection, a.since, a.until, a.entry_type, a.variety, a.planting,
                                include_superseded=a.all)
    finally:
        connection.close()
    if a.next_season:
        found = [entry for entry in found if entry.get("next_season")]

    if a.json:
        print(json.dumps(found, indent=2, default=str))
        return OK if found else NOTHING
    if not found:
        out.info("No log entries%s. Add one: garden log TYPE (garden log types lists them)."
                 % (" match" if any((a.since, a.until, a.entry_type, a.variety, a.planting, a.next_season)) else " yet"))
        return NOTHING
    replaced = {entry["supersedes"] for entry in found if entry.get("supersedes")}
    for entry in found:
        mark = "  (replaced)" if entry["id"] in replaced else ""
        out.info("%s  %-10s  %s   %s%s" % (entry["happened_on"], entry["entry_type"], describe_entry(entry),
                                          entry["id"][:8], mark))
    return OK
