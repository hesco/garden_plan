"""`garden images add VARIETY KIND URL [--html PAGE]`: use the image on a Commons file page you picked.

KIND is seedling, plant or edible. URL is a Wikimedia Commons file page (https://commons.wikimedia.org/wiki/File:...).
garden reads the licence and author from the page, accepts open licences only (public domain, CC0, CC BY, CC BY-SA),
downloads the image to DATA/local/photos and records the credit for the report. --html: the page as saved from your
browser, instead of fetching it. Every request honours the site's robots.txt (rule 7)."""
from . import db, images
from .cli import OK

TARGET, NAME, HELP = "images", "add", "use a Commons photo you picked for a variety (seedling, plant or edible)"


def add_arguments(parser):
    parser.add_argument("variety")
    parser.add_argument("kind", choices=images.KINDS)
    parser.add_argument("url", metavar="URL", help="https://commons.wikimedia.org/wiki/File:...")
    parser.add_argument("--html", metavar="PAGE", help="the file page as saved from your browser")


def run(a, out):
    root = db.data_dir(a.data_dir)
    if a.dry_run:
        out.info("Would use %s as the %s photo of %s." % (a.url, a.kind, a.variety))
        return OK
    credit = images.add_photo(root, a.variety, a.kind, a.url, saved_page=a.html, say=out.info)
    out.info("Credit: %s, %s (%s)." % (credit["author"], credit["license"], credit["page"]))
    return OK
