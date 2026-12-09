"""`garden data import-shared PATCH [--yes]`: apply a gardener's shared-data patch to this data folder (#71).

For the maintainer, in a code checkout (`garden --data-dir data data import-shared FILE`): rows added, changed and
removed in crops, seeds and templates, and crops and aliases of crop_reference.json. A row whose current values are
not the ones the patch started from is a conflict: it is listed and left alone. Without --yes nothing is written.
Then review `git diff data/`, run the tests, and commit."""
import json

from . import db, shared_patch
from .cli import OK, PROBLEMS

TARGET, NAME, HELP = "data", "import-shared", "apply a gardener's shared-data patch (maintainer, in a checkout)"


def add_arguments(parser):
    parser.add_argument("patch", metavar="PATCH")


def run(a, out):
    root = db.data_dir(a.data_dir)
    with open(a.patch, encoding="utf-8") as patch_file:
        patch = json.load(patch_file)
    out.info("Patch from garden %s, made %s:" % (patch.get("garden_version"), patch.get("made")))
    for name, counts in shared_patch.patch_summary(patch).items():
        out.info("  %-20s %s" % (name, " / ".join(str(count) for count in counts)))

    writing = a.yes and not a.dry_run
    result = shared_patch.apply_patch(patch, root, dry_run=not writing)
    for conflict in result["conflicts"]:
        out.info("WARN  " + conflict)
    for name, count in result["applied"].items():
        out.info("%s %d change(s) to %s" % ("Applied" if writing else "Would apply", count, name))
    if not writing:
        out.info("Dry run: pass --yes to write the text in %s." % root)
    else:
        out.info("Next: git diff data/, `garden data load` to see it in a database, the tests, then commit.")
    return PROBLEMS if result["conflicts"] else OK
