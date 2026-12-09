"""`garden sheet build`: generate the workbook from the database."""
import csv, os, sqlite3, sys  # noqa: F401
from . import schema, textio, db, imp_ods, check  # noqa: F401
from .db import GardenError  # noqa: F401
from .cli import OK, ERROR, USAGE, NOTHING, PROBLEMS, confirm, counts_table, print_changes, sheet_path, ask  # noqa: F401

TARGET, NAME, HELP = 'sheet', 'build', 'generate the workbook from the database'


def add_arguments(p):
    p.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/garden_plan_YEAR.ods")
    p.add_argument("--template", metavar="FILE", help="default DATA/templates/workbook.ods")
    p.add_argument("--force", action="store_true", help="overwrite even if the sheet has edits not yet pulled")


def run(a, out):
    from . import sheet
    from .uno_session import Office
    root = db.data_dir(a.data_dir)
    con = db.connect(root, readonly=True)
    tpl = os.path.abspath(a.template or sheet.default_template(root))
    if not os.path.exists(tpl):
        raise GardenError("No template at %s. Make one: `garden sheet template WORKBOOK.ods`." % tpl)
    dst = sheet_path(a, root, con)
    if os.path.exists(dst):
        props = sheet.user_props(dst)
        if sheet.PROP_BUILD in props:
            changes = [c for c in sheet.diff_sheet(con, dst) if c[0] == "change"]
            if changes and not a.force:
                out.info("%s has %d edit(s) that are not in the database:" % (dst, len(changes)))
                print_changes(changes, out)
                out.err("Run `garden sheet pull` first, or build with --force to discard them.")
                return ERROR
        elif not a.force:
            out.err("%s exists and was not made by `garden sheet build`; use -o for another file or --force." % dst)
            return ERROR
    if a.dry_run:
        out.info("Would build %s from %s and %s." % (dst, db.db_path(root), tpl))
        return OK
    if os.path.exists(dst):
        out.detail("backup: %s" % db.backup(dst, root, "before-build"))
    report = []
    with Office() as lo:
        stamp = sheet.build(lo, con, tpl, dst, report)
    for line in report:
        out.info("  " + line)
    not_in_bags = con.execute("SELECT COUNT(*) FROM plantings WHERE COALESCE(bags_to_plant, 0) > 0 "
                              "AND COALESCE(unit, 'bag') <> 'bag'").fetchone()[0]
    if not_in_bags:
        out.info("  NOTE: %d enabled planting(s) are measured in square feet, row feet or plants (#7); the workbook "
                 "still counts every amount as bags, so its numbers differ for those rows. `garden report build` and "
                 "`garden plant list` use the right units." % not_in_bags)
    out.info("Built %s (stamp %s)." % (dst, stamp))
    return OK
