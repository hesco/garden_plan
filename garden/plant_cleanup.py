"""`garden plant cleanup`: remove un-enabled rows (dry run without --yes)."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'plant', 'cleanup', 'remove un-enabled rows (dry run without --yes)'


def add_arguments(p):
    pass


def run(a, out):
    from . import plant
    from collections import Counter
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=not a.yes)
    remove, keep = plant.cleanup_plan(con)
    for p, _ in remove:
        out.detail("  - %-45s %-14s #%s %s" % (p["species_variety"], p["row_type"], p["planting_number"], p["planting_id"]))
    kept = Counter(w.split(":")[0] if not w.startswith("status") else w for _, w in keep)
    for p, w in keep:
        if w != "enabled":
            out.detail("  = %-45s %-14s #%s  %s" % (p["species_variety"], p["row_type"], p["planting_number"], w))
    out.info("%d row(s) would be removed, %d kept (%s)." % (len(remove), len(keep),
             ", ".join("%s: %d" % kv for kv in sorted(kept.items()))))
    if not remove:
        return NOTHING
    if not a.yes or a.dry_run:
        out.info("Dry run (-v lists the rows). Pass --yes to remove them; their inputs stay in the planting templates.")
        return OK
    out.info("backup: %s" % db.backup(db.db_path(root), root, "before-cleanup"))
    with con:
        plant.apply_cleanup(con, remove)
    out.info("Removed %d row(s). `garden plant enable VARIETY` brings plantings back." % len(remove))
    return OK
