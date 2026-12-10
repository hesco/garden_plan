"""`garden data load`: rebuild garden.sqlite from the text (dataops.read_text / load_text)."""
from . import dataops, db
from .cli import OK, ERROR, NOTHING, confirm, counts_table

TARGET, NAME, HELP = 'data', 'load', 'rebuild garden.sqlite from the text'


def add_arguments(p):
    group = p.add_mutually_exclusive_group()
    group.add_argument("--replace", action="store_true", help="rebuild from scratch (default)")
    group.add_argument("--merge", action="store_true", help="upsert the text into the existing database; text wins")


def run(a, out):
    root = db.data_dir(a.data_dir)
    data, warnings = dataops.read_text(root)
    for warning in warnings:
        (out.err if warning.startswith("WARNING") else out.detail)(warning if warning.startswith("WARNING")
                                                                    else "  " + warning)
    path = db.db_path(root)
    unsaved = dataops.unsaved_changes(root)
    out.info("Text in %s:" % root)
    counts_table({table: len(rows) for table, (_, rows) in data.items()}, out)

    if unsaved is not None and not a.merge:
        if not unsaved:
            out.info("Database already matches the text.")
            return NOTHING
        if a.dry_run:
            out.info("Dry run: would rebuild %s from text (it differs in: %s)." % (path, ", ".join(unsaved)))
            return OK
        out.info("The database has changes that are not in the text dump (%s). Rebuilding discards them;"
                 " run `garden data dump` first to keep them." % ", ".join(unsaved))
        if not confirm(a, out, "Rebuild %s from text" % path):
            return ERROR
    elif a.dry_run:
        out.info("Dry run: would %s %s." % ("merge the text into" if a.merge else "create", path))
        return OK

    loaded = dataops.load_text(root, data, merge=a.merge)
    if loaded["backup"]:
        out.info("backup: %s" % loaded["backup"])
    out.info("Loaded (%s) into %s:" % (loaded["mode"], path))
    counts_table(loaded["counts"], out)
    return OK
