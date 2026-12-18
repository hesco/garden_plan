"""`garden data import-ods`: import a garden_plan .ods workbook (dataops.read_workbook / install_workbook_rows)."""
from . import dataops, db
from .cli import OK, ERROR, confirm, counts_table

TARGET, NAME, HELP = 'data', 'import-ods', 'import a garden_plan .ods workbook'


def add_arguments(p):
    p.add_argument("file", metavar="FILE")


def run(a, out):
    root = db.data_dir(a.data_dir)
    rows, report = dataops.read_workbook(a.file)
    before = dataops.current_counts(root)
    out.info("Import from %s:" % a.file)
    counts_table({table: len(table_rows) for table, table_rows in rows.items()}, out, before)
    for line in report:
        out.info("  " + line)
    if any(line.startswith("ERROR") for line in report):
        out.err("Import refused: fix the errors above in the workbook.")
        return ERROR
    if a.dry_run:
        out.info("Dry run: nothing written.")
        return OK

    path = db.db_path(root)
    if before is not None:
        out.info("%s exists; importing replaces every table in it." % path)
        if not confirm(a, out, "Replace %s with the workbook's data" % path):
            return ERROR
    installed = dataops.install_workbook_rows(root, rows, a.file)
    if installed["backup"]:
        out.info("backup: %s" % installed["backup"])
    if installed["kept_shipped"]:
        out.info("Kept %d crop(s) garden ships that the workbook doesn't list, with their planting templates: %s"
                 % (len(installed["kept_shipped"]), ", ".join(installed["kept_shipped"])))
    out.info("Wrote %s. Next: `garden data check`, then `garden data dump`." % path)
    return OK
