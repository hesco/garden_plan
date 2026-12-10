"""The garden report, made from the database and the Python model; no LibreOffice (#56).

    from garden import report
    result = report.build(data_folder, output_folder)       # {"pdf": path, "pages": n, "sections": [...]}

content.py   what the report says, as data (sections, tables, chart series): also for a GUI (#25)
charts.py    the charts, as SVG
render.py    HTML, printed with Playwright's Chromium, merged with page numbers and bookmarks
report.css   the look
"""
import os
import shutil
import tempfile

from .. import db

REPORT_NAME = "garden_plan_%d_report.pdf"


def default_photo_folder(data_folder):
    """Plant photos from `garden images add` / `fetch`: the first of these folders that has any."""
    workspace = os.path.dirname(os.path.abspath(data_folder))
    for folder in (os.path.join(workspace, "photos"), os.path.join(data_folder, "local", "photos"),
                   os.path.join(data_folder, "local", "out", "photos"), os.path.abspath("photos")):
        if has_images(folder):
            return folder
    return None


def has_images(folder):
    if not os.path.isdir(folder):
        return False
    return any(name.lower().endswith((".jpg", ".jpeg", ".png")) for _, _, names in os.walk(folder) for name in names)


def build(data_folder, output_folder, photo_folder=None, vendor_photos=True, template_workbook=None, keep_work=False):
    """Make the report PDF in output_folder. Returns {"pdf", "pages", "sections": [(title, first page, pages)]}.
    Raises GardenError when Playwright is missing."""
    from . import content, render
    from .. import seed

    connection = db.connect(data_folder, readonly=True)
    try:
        photos = seed.variety_photos(connection, data_folder) if vendor_photos else None
        report = content.report_content(connection, data_folder, photo_folder=photo_folder, vendor_photos=photos,
                                        template_workbook=template_workbook)
    finally:
        connection.close()

    os.makedirs(output_folder, exist_ok=True)
    pdf_path = os.path.join(output_folder, REPORT_NAME % report.year)
    work_folder = tempfile.mkdtemp(prefix="garden_report_", dir=output_folder)
    try:
        sections = render.print_report(report, pdf_path, work_folder)
    finally:
        if not keep_work:
            shutil.rmtree(work_folder, ignore_errors=True)
    return {
        "pdf": pdf_path,
        "pages": sum(section.pages for section in sections),
        "sections": [(section.title, section.first_page, section.pages) for section in sections],
        "work_folder": work_folder if keep_work else None,
    }
