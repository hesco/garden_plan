"""`garden upgrade refresh-shared --since FOLDER`: bring the project's newer shared data into this garden (#151 Q3).

FOLDER holds the shared data the previous version shipped (`garden upgrade install` snapshots it before switching).
The changes the project made since are applied to this garden's text; any row you changed yourself is left alone
and listed (rule 4). `garden upgrade install` runs this, then `garden data load`; run by hand, follow it with
`garden data load` too."""
from . import cli, db, upgrading
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'upgrade', 'refresh-shared', "bring the project's newer shared data into this garden (install runs it)"


def add_arguments(p):
    p.add_argument("--since", metavar="FOLDER", required=True,
                   help="the shared data the previous version shipped (install makes this snapshot)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    preview = upgrading.refresh_shared(root, a.since, dry_run=True)
    if not preview["summary"]:
        out.info("No changes to the shared data since that version.")
        return NOTHING
    for name, counts in preview["summary"].items():
        out.info("  %-20s %s" % (name, " / ".join(str(count) for count in counts)))
    if a.dry_run or not cli.confirm(a, out, "Apply the project's changes to %s" % root):
        return OK if a.dry_run else NOTHING

    result = upgrading.refresh_shared(root, a.since)
    for name, count in result["applied"].items():
        out.info("ok    %s: %d change(s)" % (name, count))
    for conflict in result["conflicts"]:
        out.info("WARN  kept yours: " + conflict)
    return OK
