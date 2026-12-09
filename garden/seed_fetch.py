"""`garden seed fetch URL [URL ...]`: read seed-vendor product pages into records you can check before applying.

Records go to DATA/local/seed_ingest/<site-product>.json, with the page beside them. Each says what it found and what it
did not (`found` / `NOT found`); edit a record only to correct the parser. Up to 3 of the vendor's product photos are
kept in DATA/local/seed_ingest/images/ (--no-images: none); they are the vendor's, for your own plan.

garden identifies itself honestly, obeys robots.txt, waits --sleep seconds between pages and does not work around sites
that refuse automated requests: save such a page from your browser and pass it with --html PAGE --url URL. A page saved
with its images (PAGE_files/) gives its photos without a download."""
import os

from . import db, seed
from .cli import OK, ERROR

TARGET, NAME, HELP = "seed", "fetch", "read vendor product pages into records (JSON) to check"


def add_arguments(parser):
    parser.add_argument("urls", metavar="URL", nargs="*")
    parser.add_argument("--html", metavar="PAGE", help="a product page saved from your browser (offline)")
    parser.add_argument("--url", metavar="URL", help="the address the --html page came from")
    parser.add_argument("--out", metavar="DIR", help="where to write records (default: DATA/local/seed_ingest)")
    parser.add_argument("--sleep", type=float, default=5.0, metavar="SECONDS", help="pause between pages")
    parser.add_argument("--no-images", action="store_true", help="do not keep the vendor's product photos")
    parser.add_argument("--render", action="store_true",
                        help="load pages in headless Chromium first (pages built by JavaScript; needs playwright)")


def default_out_folder(args):
    return os.path.join(db.data_dir(args.data_dir), "local", "seed_ingest")


def fetch(args, out):
    """The paths of the records written."""
    if not args.urls and not args.html:
        return []
    return seed.fetch_records(args.urls, args.out or default_out_folder(args), args.sleep, saved_page=args.html,
                              saved_page_url=args.url, use_browser=args.render, say=out.info,
                              with_images=not args.no_images)


def run(args, out):
    if args.dry_run:
        out.info("Would read %d page(s) into %s." % (len(args.urls) + (1 if args.html else 0),
                                                       args.out or default_out_folder(args)))
        return OK
    paths = fetch(args, out)
    if not paths:
        out.err("Nothing read: give one or more URLs, or --html PAGE --url URL.")
        return ERROR
    out.info("Next: check the records, then `garden seed apply %s`." % " ".join(paths))
    return OK
