"""`garden sheet build`: generate the workbook from the database (sheet.edits_not_pulled / build_workbook)."""
import os

from . import db
from .db import GardenError
from .cli import OK, ERROR, print_changes, sheet_path

TARGET, NAME, HELP = 'sheet', 'build', 'generate the workbook from the database'


def add_arguments(p):
    p.add_argument("-o", "--output", metavar="FILE", help="default DATA/local/out/garden_plan_YEAR.ods")
    p.add_argument("--template", metavar="FILE", help="default DATA/templates/workbook.ods")
    p.add_argument("--force", action="store_true", help="overwrite even if the sheet has edits not yet pulled")
    p.add_argument("--writer", choices=("auto", "odf", "uno"), default="auto",
                   help="odf: write the workbook directly, no LibreOffice needed (#13); uno: through LibreOffice, "
                        "for one more release; auto (default): odf")


def choose_writer(requested):
    """odf or uno. auto is odf (#13 phase 4): the same workbook as LibreOffice's build, without LibreOffice. uno
    stays available for one release, as the LibreOffice report pipeline did before 0.30.0."""
    return "odf" if requested == "auto" else requested


def run(a, out):
    from . import sheet
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=True)
    try:
        template = os.path.abspath(a.template or sheet.template_to_build_from(root))
        if not os.path.exists(template):
            raise GardenError("No template at %s. Make one: `garden sheet template WORKBOOK.ods`." % template)
        destination = sheet_path(a, root, connection)
        existing = sheet.edits_not_pulled(connection, destination)
        if existing["changes"] and not a.force:
            out.info("%s has %d edit(s) that are not in the database:" % (destination, len(existing["changes"])))
            print_changes(existing["changes"], out)
            out.err("Run `garden sheet pull` first, or build with --force to discard them.")
            return ERROR
        if existing["exists"] and not existing["made_by_garden"] and not a.force:
            out.err("%s exists and was not made by `garden sheet build`; use -o for another file or --force."
                    % destination)
            return ERROR
        if a.dry_run:
            out.info("Would build %s from %s and %s." % (destination, db.db_path(root), template))
            return OK
        built = sheet.build_workbook(connection, root, template, destination, writer=choose_writer(a.writer))
    finally:
        connection.close()

    out.detail("writer: %s" % built["writer"])
    if built["backup"]:
        out.detail("backup: %s" % built["backup"])
    for line in built["report"]:
        out.info("  " + line)
    out.info("Built %s (stamp %s)." % (built["path"], built["stamp"]))
    return OK
