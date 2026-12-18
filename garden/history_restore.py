"""`garden history restore DATE|ID`: bring your plan back to a snapshot (#295).

DATE is YYYY-MM-DD or "YYYY-MM-DD HH:MM" (the last snapshot made by then); ID is a snapshot's id from `garden
history`, or its first letters. Nothing is lost (rule 4): the plan as it is now is kept as a snapshot first, the
database is backed up, and the restored plan is saved as a new snapshot, so a restore can itself be undone by
restoring the snapshot before it."""
import time

from . import db, history
from .cli import OK, confirm

TARGET, NAME, HELP = "history", "restore", "bring your plan back to a snapshot (by date or id); nothing is lost"


def add_arguments(parser):
    parser.add_argument("wanted", metavar="DATE|ID", help='a snapshot id (or its first letters), or a date: '
                                                         'YYYY-MM-DD or "YYYY-MM-DD HH:MM"')


def run(a, out):
    root = db.data_dir(a.data_dir)
    entry = history.find_entry(root, a.wanted)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["when"]))

    out.info("Restore the plan as it was on %s (%s): %s" % (when, entry["short"], entry["subject"]))
    if a.dry_run:
        return OK
    if not confirm(a, out, "Restore it (your plan as it is now is kept in the history)"):
        return OK

    outcome = history.restore(root, a.wanted, "garden history restore " + a.wanted)
    if outcome["before"]:
        out.info("Kept the plan as it was: snapshot %s." % outcome["before"]["id"][:8])
    if outcome["after"]:
        out.info("Restored: snapshot %s. `garden history` lists it." % outcome["after"]["id"][:8])
    else:
        out.info("The plan already matched that snapshot: nothing changed.")
    return OK
