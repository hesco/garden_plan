"""`garden log retract ID`: withdraw an entry made in error (#154). Nothing is deleted (append-only, Q6): a new
`retract` entry supersedes it, so the history stays, and the entry no longer counts in lists and totals. To correct
an entry instead, log it again with `--supersedes ID`."""
from . import db, identity, journal
from .cli import NOTHING, OK, confirm

TARGET, NAME, HELP = "log", "retract", "withdraw an entry made in error (it stays in the history)"


def add_arguments(p):
    p.add_argument("entry_id", metavar="ID")
    p.add_argument("--note", help="why")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir), readonly=a.dry_run)
    try:
        entry = journal.find(connection, a.entry_id)
        what = "%s %s (%s)" % (entry["entry_type"], entry["happened_on"], entry["id"][:8])
        if a.dry_run or not confirm(a, out, "Retract %s" % what):
            return NOTHING
        retraction = journal.retract(connection, entry["id"], a.note, recorded_by=identity.default_name())
    finally:
        connection.close()
    out.info("ok    retracted %s   (id %s)" % (what, retraction["id"][:8]))
    return OK
