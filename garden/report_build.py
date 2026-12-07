"""`garden report build`: the PDF report from the database, into DATA/local/out/report/.

The report is made in-process from the database and the Python model (garden/report, #56): no LibreOffice, seconds
not minutes. If the workbook `garden sheet build` made has edits that were not pulled, it stops: pull them
(`garden sheet pull`) so the report and the database agree, or pass --force to report the database as it is.

--legacy runs the old pipeline instead (scripts/build_report.py: LibreOffice prints the workbook, rebuilt first when
the database changed); --sheet FILE reports any garden_plan workbook as it is with that pipeline. Both go in a
later release."""
import json, os, subprocess, sys
from . import db, paths, plantexts, sheet
from .db import GardenError
from .cli import OK, ERROR, sheet_path, print_changes

TARGET, NAME, HELP = "report", "build", "build the PDF report (rebuilds the workbook first if needed)"
SCRIPTS = paths.legacy_scripts()


def add_arguments(p):
    p.add_argument("-o", "--output", metavar="DIR", help="default DATA/local/out/report")
    p.add_argument("--no-vendor-photos", action="store_true",
                   help="leave out the vendors' product photos (for a report you will share: they are the vendors')")
    p.add_argument("--photos", metavar="DIR", help="plant photos (scripts/fetch_photos.py); default: the first of "
                   "WORKSPACE/photos, DATA/local/photos, DATA/local/out/photos, ./photos that has any")
    p.add_argument("--legacy", action="store_true", help="the old LibreOffice pipeline (scripts/build_report.py)")
    p.add_argument("--sheet", metavar="FILE", help="report this workbook as it is (legacy pipeline)")
    p.add_argument("--template", metavar="FILE", help="workbook template: Read me and Columns texts, and the legacy "
                   "rebuild (default DATA/templates/workbook.ods)")
    p.add_argument("--force", action="store_true", help="report even if the workbook has edits not yet pulled")


def _ensure_sheet(a, out, root):
    """The workbook to report: built or rebuilt from the database when needed."""
    con = db.connect(root, readonly=True)
    a.file = None
    a_out = a.output
    a.output = None
    path = sheet_path(a, root, con)
    a.output = a_out
    reason = None
    if not os.path.exists(path):
        reason = "no workbook yet"
    else:
        stamp = sheet.user_props(path).get(sheet.PROP_BUILD)
        if stamp is None:
            raise GardenError("%s was not made by `garden sheet build`; use --sheet to report it as it is" % path)
        changes = [c for c in sheet.diff_sheet(con, path) if c[0] == "change"]
        if changes:
            out.info("%s has %d edit(s) not in the database:" % (path, len(changes)))
            print_changes(changes, out)
            if not a.force:
                out.err("Run `garden sheet pull` first, or --force to report the workbook as it is.")
                return None
            return path
        now = sheet.db_hash(con)
        synced = dict(con.execute("SELECT key, value FROM meta").fetchall()).get("sheet_synced:" + stamp)
        if now not in (stamp, synced):
            reason = "the database changed after the workbook was built"
    if reason:
        tpl = os.path.abspath(a.template or sheet.default_template(root))
        if not os.path.exists(tpl):
            raise GardenError("No template at %s. Make one: `garden sheet template WORKBOOK.ods`." % tpl)
        out.info("Building the workbook (%s)." % reason)
        if a.dry_run:
            return path
        from .uno_session import Office
        report = []
        with Office() as lo:
            sheet.build(lo, con, tpl, path, report, plantexts.filled_texts(con, root))
        for line in report:
            out.detail("  " + line)
    return path


VENDOR_PHOTOS_VARIABLE = "GARDEN_VENDOR_PHOTOS"      # read by scripts/build_appendix.py


def write_vendor_photo_list(data_folder, report_folder):
    """Write {variety: [{"file", "credit", ...}]} of the vendors' product photos (#27) for the appendix; the path,
    or None when there are none."""
    from . import seed
    connection = db.connect(data_folder, readonly=True)
    try:
        photos = seed.variety_photos(connection, data_folder)
    finally:
        connection.close()
    if not photos:
        return None
    os.makedirs(report_folder, exist_ok=True)
    path = os.path.join(report_folder, "_vendor_photos.json")
    with open(path, "w", encoding="utf-8") as photo_list:
        json.dump(photos, photo_list, indent=1, ensure_ascii=False)
    return path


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
    root = db.data_dir(a.data_dir)
    if a.legacy or a.sheet:
        return run_legacy(a, out, root)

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


LEGACY_NOTICE = ("--legacy is deprecated: the LibreOffice report pipeline (scripts/build_report.py and its stages) "
                 "will be removed one release after the new renderer (#56 phase 6). Plain `garden report build` "
                 "makes the same report without LibreOffice. Tell us on the tracker if you still need --legacy.")
LEGACY_WARNED_VARIABLE = "GARDEN_LEGACY_WARNED"     # set for the script, so it does not warn a second time


def run_legacy(a, out, root):
    """The old pipeline: LibreOffice prints the workbook (scripts/build_report.py)."""
    if a.sheet:
        path = os.path.abspath(a.sheet)
        if not os.path.exists(path):
            raise GardenError("No such file: %s" % path)
    else:
        path = _ensure_sheet(a, out, root)
        if path is None:
            return ERROR
    dest = os.path.abspath(a.output or os.path.join(root, "local", "out", "report"))
    out.info("WARNING: " + LEGACY_NOTICE)
    from .report import default_photo_folder
    photos = os.path.abspath(a.photos) if a.photos else default_photo_folder(root)       # garden images fetch (#29)
    cmd = [sys.executable, os.path.join(SCRIPTS, "build_report.py"), path, dest] + ([photos] if photos else [])
    if a.dry_run:
        out.info("Would run: %s" % " ".join(cmd))
        return OK
    out.info("Report from %s into %s (takes a few minutes)." % (path, dest))
    environment = dict(os.environ)
    environment[LEGACY_WARNED_VARIABLE] = "1"
    if not a.no_vendor_photos:
        photos_file = write_vendor_photo_list(root, dest)
        if photos_file:
            environment[VENDOR_PHOTOS_VARIABLE] = photos_file
            out.detail("vendor photos: %s" % photos_file)
    r = subprocess.run(cmd, stdout=None if a.verbose else subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       env=environment)
    if r.returncode != 0:
        tail = "\n".join((r.stdout or "").strip().splitlines()[-12:])
        out.err(tail)
        raise GardenError("the report pipeline failed (exit %s); rerun with -v to see every step" % r.returncode)
    pdfs = sorted(f for f in os.listdir(dest) if f.endswith("_report.pdf"))
    for f in pdfs:
        out.info("Wrote %s" % os.path.join(dest, f))
    return OK
