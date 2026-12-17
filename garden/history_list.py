"""`garden history [list]`: the snapshots of your plan, newest first (#295).

garden keeps snapshots of the plan: when garden closes after a change, when you ask (`garden history save`), and,
if you chose periodic in `garden init`, every few changes or minutes. Each line has the snapshot's date, its id and
what changed. `garden history restore DATE|ID` brings one back. The history is
a git repository (DATA/local/history.git, or your plan's own repository if `garden save --init-local` made one), so
git can read it too: `git --git-dir DATA/local/history.git log -p`."""
import time

from . import db, history
from .cli import OK, NOTHING

TARGET, NAME, HELP = "history", "list", "the snapshots of your plan, newest first"
DEFAULT = True


def add_arguments(parser):
    parser.add_argument("-n", "--number", type=int, default=20, metavar="N",
                        help="show the last N snapshots (default 20; 0 for all)")
    parser.add_argument("--full", action="store_true", help="every change of each snapshot, not just its first line")


def run(a, out):
    root = db.data_dir(a.data_dir)
    snapshots = history.entries(root, limit=a.number or None)
    if not snapshots:
        out.info("No snapshots yet: one is made after each change to the plan.")
        return NOTHING

    for entry in snapshots:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["when"]))
        out.info("%s  %s  %s" % (when, entry["short"], entry["subject"]))
        if a.full:
            for line in entry["message"].splitlines()[2:]:
                out.info("                            " + line)
    return OK
