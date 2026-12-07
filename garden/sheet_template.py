"""`garden sheet template`: make the workbook template from a garden_plan .ods."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'sheet', 'template', 'make the workbook template from a garden_plan .ods'


def add_arguments(p):
    p.add_argument("file", metavar="WORKBOOK")
    p.add_argument("-o", "--output", metavar="FILE", help="default DATA/templates/workbook.ods")


def run(a, out):
    from . import sheet
    from .uno_session import Office
    root = db.data_dir(a.data_dir)
    dst = os.path.abspath(a.output or sheet.default_template(root))
    if not os.path.exists(a.file):
        raise GardenError("No such file: %s" % a.file)
    if a.dry_run:
        out.info("Would write template %s from %s." % (dst, a.file))
        return OK
    if os.path.exists(dst) and not confirm(a, out, "Replace template %s" % dst):
        return ERROR
    report = []
    with Office() as lo:
        sheet.make_template(lo, a.file, dst + ".new.ods", report)
    os.replace(dst + ".new.ods", dst)
    for line in report:
        out.info("  " + line)
    out.info("Wrote template %s (%d KB)." % (dst, os.path.getsize(dst) // 1024))
    return OK
