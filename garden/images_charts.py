"""`garden images charts [--png] [--only TEXT] [-o DIR]`: one harvest chart per variety you grow.

The weekly anticipated-harvest chart of each variety with a planting enabled, from the database and garden.model: the
same chart as the report's variety page. SVG by default (--png for pictures), into DATA/local/out/images."""
import os

from . import db, images
from .cli import OK, NOTHING

TARGET, NAME, HELP = "images", "charts", "a harvest chart per variety you grow (SVG or PNG)"


def add_arguments(parser):
    parser.add_argument("--png", action="store_true", help="PNG pictures instead of SVG")
    parser.add_argument("--only", metavar="TEXT", help="only varieties whose name contains TEXT")
    parser.add_argument("-o", "--output", metavar="DIR", help="default DATA/local/out/images")


def run(a, out):
    root = db.data_dir(a.data_dir)
    folder = os.path.abspath(a.output) if a.output else images.chart_folder(root)
    connection = db.connect(root, readonly=True)
    try:
        if a.dry_run:
            count = len(images.enabled_varieties(connection, a.only))
            out.info("Would write %d chart(s) into %s." % (count, folder))
            return OK
        written = images.make_charts(connection, root, folder, "png" if a.png else "svg", a.only)
    finally:
        connection.close()
    for path in written:
        out.detail("  " + path)
    if not written:
        out.info("No variety has a planting enabled (bags_to_plant above 0).")
        return NOTHING
    out.info("Wrote %d chart(s) into %s." % (len(written), folder))
    return OK
