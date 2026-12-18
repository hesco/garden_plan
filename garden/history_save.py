"""`garden history save [-m MESSAGE]`: keep a snapshot of your plan now (#295).

The command behind the window's commit button. Every change not yet in a snapshot goes into this one, with your
message as its first line (or what changed, in plain words). When nothing changed since the last snapshot, it says
so and keeps nothing."""
from . import db, history
from .cli import OK, NOTHING

TARGET, NAME, HELP = "history", "save", "keep a snapshot of your plan now (the commit button), with your message"


def add_arguments(parser):
    parser.add_argument("-m", "--message", help="the snapshot's first line (default: what changed)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    if not history.available():
        history.warn_once(root, out)
        return NOTHING
    if a.dry_run:
        pending = history.read_pending(root)
        out.info("Would keep a snapshot of %d change(s) not yet in the history." % pending["changes"])
        return OK

    saved = history.save_now(root, a.message)
    if saved is None:
        out.info("Nothing to save: the plan is as the last snapshot left it.")
        return NOTHING
    out.info("Saved snapshot %s: %s" % (saved["id"][:8], saved["message"].splitlines()[0]))
    return OK
