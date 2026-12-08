"""`garden data import-ods`: import a garden_plan .ods workbook."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'data', 'import-ods', 'import a garden_plan .ods workbook'


def add_arguments(p):
    p.add_argument("file", metavar="FILE")


def shared_rows_not_in_workbook(name, data_folder):
    """A table the workbook does not carry (the education library, plant families, #106): this garden's text copy,
    else the shipped one, as rows in the table's column order."""
    from . import paths
    for folder in (data_folder, paths.shipped_data()):
        found = textio.read_table(name, folder)
        if found:
            header, table_rows = found
            columns = schema.TABLES[name][1]
            return [tuple(dict(zip(header, row)).get(column) for column in columns) for row in table_rows]
    return []


def run(a, out):
    root = db.data_dir(a.data_dir)
    if not os.path.exists(a.file):
        raise GardenError("No such file: %s" % a.file)
    try:
        items, report = imp_ods.read_workbook(a.file)
    except ValueError as e:
        raise GardenError(str(e))
    rows = {name: imp_ods.to_rows(name, items.get(name, [])) for name in schema.TABLES}
    for name in schema.NOT_IN_WORKBOOK:
        rows[name] = shared_rows_not_in_workbook(name, root)
    for name, r in rows.items():
        dup = imp_ods.duplicate_keys(name, r)
        if dup:
            report.append("ERROR: %s: duplicate key(s) %s" % (name, "; ".join(dup[:10])))
    p = db.db_path(root)
    before = None
    if os.path.exists(p):
        con = db.connect(root, readonly=True, check_version=False)
        try:
            before = db.counts(con)
        except sqlite3.Error:
            before = {}
        con.close()
    out.info("Import from %s:" % a.file)
    counts_table({t: len(r) for t, r in rows.items()}, out, before)
    for line in report:
        out.info("  " + line)
    if any(l.startswith("ERROR") for l in report):
        out.err("Import refused: fix the errors above in the workbook.")
        return ERROR
    if a.dry_run:
        out.info("Dry run: nothing written.")
        return OK
    if before is not None:
        out.info("%s exists; importing replaces every table in it." % p)
        if not confirm(a, out, "Replace %s with the workbook's data" % p):
            return ERROR
        out.info("backup: %s" % db.backup(p, root, "before-import"))
    con, tmp = db.new_db_file(root)
    try:
        for name, r in rows.items():
            db.insert(con, name, r)
        con.execute("INSERT INTO meta VALUES ('imported_from', ?)", (os.path.abspath(a.file),))
    except Exception:
        con.close()
        os.remove(tmp)
        raise
    db.install_db_file(con, tmp, root)
    out.info("Wrote %s. Next: `garden data check`, then `garden data dump`." % p)
    return OK
