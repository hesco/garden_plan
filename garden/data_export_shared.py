"""`garden data export-shared [-o FILE]`: your corrections to the shared data, as a patch for the project (#71).

Compares this garden's crops, seeds, templates and crop_reference.json with the data the program shipped, and
writes the rows you added, changed or removed (JSON). Send the file to the maintainer (attach it to an issue);
`garden data import-shared FILE` applies it in a code checkout. Rows still marked "estimated" are flagged."""
import json
import os

from . import db, shared_patch
from .cli import OK, NOTHING

TARGET, NAME, HELP = "data", "export-shared", "your corrections to the shared data, as a patch for the project"


def add_arguments(parser):
    parser.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/shared-data-patch-DATE.json")


def run(a, out):
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=True)
    try:
        patch = shared_patch.export_patch(connection, root)
    finally:
        connection.close()
    summary = shared_patch.patch_summary(patch)
    if not summary:
        out.info("Your shared data matches what the program shipped: nothing to send.")
        return NOTHING

    for name, counts in summary.items():
        if name == "crop_reference":
            out.info("  %-20s %d crop(s), %d alias(es)" % (name, *counts))
        else:
            out.info("  %-20s %d added, %d changed, %d removed" % (name, *counts))
    flagged = sum(1 for changes in patch["tables"].values() for row in changes["added"] if row.get("_estimated"))
    if flagged:
        out.info("  %d added row(s) hold estimated values (flagged in the patch)" % flagged)

    path = os.path.abspath(a.output or os.path.join(root, "local", "out", "shared-data-patch-%s.json" % patch["made"]))
    if a.dry_run:
        out.info("Would write %s." % path)
        return OK
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as patch_file:
        json.dump(patch, patch_file, indent=1, ensure_ascii=False, default=str)
        patch_file.write("\n")
    out.info("Wrote %s. Attach it to an issue for the maintainer (`garden data import-shared` applies it)." % path)
    return OK
