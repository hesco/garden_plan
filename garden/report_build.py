"""`garden report build`: the PDF report from the database, into DATA/local/out/report/.

The report is made in-process from the database and the Python model (garden/report, #56): no LibreOffice, seconds
not minutes. If the workbook `garden sheet build` made has edits that were not pulled, it stops: pull them
(`garden sheet pull`) so the report and the database agree, or pass --force to report the database as it is.

The old LibreOffice pipeline (`--legacy`, `--sheet FILE`, scripts/build_report.py) was deprecated in 0.29.0 and removed
after it (#56 phase 6)."""
import argparse
import os

from . import db, sheet
from .db import GardenError
from .cli import OK, ERROR, print_changes

TARGET, NAME, HELP = "report", "build", "build the PDF report from the database (no LibreOffice)"
LEGACY_REMOVED = ("the LibreOffice report pipeline (--legacy, --sheet) was removed after 0.29.0 (#56 phase 6); "
                  "plain `garden report build` makes the same report from the database")


def add_arguments(p):
    p.add_argument("-o", "--output", metavar="DIR", help="default DATA/local/out/report")
    p.add_argument("--no-vendor-photos", action="store_true",
                   help="leave out the vendors' product photos (for a report you will share: they are the vendors')")
    p.add_argument("--photos", metavar="DIR", help="plant photos (garden images add / fetch); default: the first of "
                   "WORKSPACE/photos, DATA/local/photos, DATA/local/out/photos, ./photos that has any")
    p.add_argument("--template", metavar="FILE", help="workbook template for the Read me and Columns texts "
                   "(default DATA/templates/workbook.ods)")
    p.add_argument("--force", action="store_true", help="report even if the workbook has edits not yet pulled")
    p.add_argument("--legacy", action="store_true", help=argparse.SUPPRESS)       # removed: explains, then stops
    p.add_argument("--sheet", metavar="FILE", help=argparse.SUPPRESS)


def unpulled_edits(data_folder):
    """Edits in the built workbook (if there is one) that are not in the database."""
    connection = db.connect(data_folder, readonly=True)
    try:
        path = sheet.default_out(data_folder, connection)
        if not os.path.exists(path) or sheet.user_props(path).get(sheet.PROP_BUILD) is None:
            return path, []
        return path, [change for change in sheet.diff_sheet(connection, path) if change[0] == "change"]
    finally:
        connection.close()


def run(a, out):
    if a.legacy or a.sheet:
        raise GardenError(LEGACY_REMOVED)
    root = db.data_dir(a.data_dir)

    path, edits = unpulled_edits(root)
    if edits:
        out.info("%s has %d edit(s) not in the database:" % (path, len(edits)))
        print_changes(edits, out)
        if not a.force:
            out.err("Run `garden sheet pull` first, or --force to report the database as it is.")
            return ERROR
    from . import report
    destination = os.path.abspath(a.output or os.path.join(root, "local", "out", "report"))
    photos = os.path.abspath(a.photos) if a.photos else report.default_photo_folder(root)
    if a.dry_run:
        out.info("Would write the report into %s (plant photos: %s)." % (destination, photos or "none"))
        return OK
    out.info("Report from %s into %s." % (os.path.join(root, "local", "garden.sqlite"), destination))
    out.detail("plant photos: %s" % (photos or "none found"))
    result = report.build(root, destination, photo_folder=photos, vendor_photos=not a.no_vendor_photos,
                          template_workbook=os.path.abspath(a.template) if a.template else None)
    for title, first_page, pages in result["sections"]:
        out.detail("  page %3d  %s (%d)" % (first_page, title, pages))
    out.info("Wrote %s (%d pages)" % (result["pdf"], result["pages"]))
    return OK
