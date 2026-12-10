"""`garden images add VARIETY KIND URL [--html PAGE]`: use a Wikimedia Commons image you picked.

KIND is seedling, plant or edible. URL is any Commons address for the image: its file page
(https://commons.wikimedia.org/wiki/File:...), the image itself or a thumbnail of it (upload.wikimedia.org/...).
Quote it: a URL with & in it is otherwise cut short by the shell. garden asks the Commons API for the file's license
and author, accepts open licenses only (public domain, CC0, CC BY, CC BY-SA), downloads the image to
DATA/local/photos and records the credit for the report. --html: the file page as saved from your browser, read
instead of asking Commons."""
from . import db, images
from .cli import OK

TARGET, NAME, HELP = "images", "add", "use a Commons photo you picked for a variety (seedling, plant or edible)"


def add_arguments(parser):
    parser.add_argument("variety")
    parser.add_argument("kind", choices=images.KINDS)
    parser.add_argument("url", metavar="URL", help="the file page (https://commons.wikimedia.org/wiki/File:...) or the image's address; quote it")
    parser.add_argument("--html", metavar="PAGE", help="the file page as saved from your browser")


def run(a, out):
    root = db.data_dir(a.data_dir)
    if a.dry_run:
        out.info("Would use %s as the %s photo of %s." % (a.url, a.kind, a.variety))
        return OK
    credit = images.add_photo(root, a.variety, a.kind, a.url, saved_page=a.html, say=out.info)
    out.info("Credit: %s, %s (%s)." % (credit["author"], credit["license"], credit["page"]))
    return OK
