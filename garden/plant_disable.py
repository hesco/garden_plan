"""`garden plant disable`: set a variety's rows to 0 bags (dry run without --yes; plant.disable_variety)."""
from . import codes, db, plant
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'plant', 'disable', "set a variety's rows to 0 bags (dry run without --yes)"


def add_arguments(p):
    p.add_argument("variety", metavar="VARIETY", help="its name, or its code (garden find TEXT)")


def run(a, out):
    root = db.data_dir(a.data_dir)
    applying = a.yes and not a.dry_run
    connection = db.connect(root, readonly=not applying)
    try:
        a.variety = codes.resolve_argument(connection, "variety", a.variety, out)
        rows = plant.enabled_rows(connection, a.variety)
        for row in rows:
            out.info("  %-45s %-14s #%s %s bags %s -> 0" % row)
        if not rows:
            out.info("Nothing to do: no enabled rows for %s." % a.variety)
            return NOTHING
        if not applying:
            out.info("Dry run: pass --yes to set %d row(s) to 0 bags." % len(rows))
            return OK
        out.detail("backup: %s" % db.backup(db.db_path(root), root, "before-disable"))
        plant.disable_variety(connection, a.variety)
    finally:
        connection.close()
    out.info("Disabled %d row(s)." % len(rows))
    return OK
