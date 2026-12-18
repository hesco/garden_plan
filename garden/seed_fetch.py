"""`garden seed fetch URL [URL ...]`: read seed-vendor product pages into records you can check before applying.

Records go to DATA/local/seed_ingest/<site-product>.json, with the page beside them. Each says what it found and what it
did not (`found` / `NOT found`); edit a record only to correct the parser. Up to 3 of the vendor's product photos are
kept in DATA/local/seed_ingest/images/ (--no-images: none); they are the vendor's, for your own plan.

garden identifies itself honestly, obeys robots.txt, waits --sleep seconds between pages and does not work around sites
that refuse automated requests: save such a page from your browser and pass it with --html PAGE --url URL. A page saved
with its images (PAGE_files/) gives its photos without a download."""
import os

from . import db, seed, seedpage
from .db import GardenError
from .cli import OK, ERROR

TARGET, NAME, HELP = "seed", "fetch", "read vendor product pages into records (JSON) to check"


def add_arguments(parser):
    parser.add_argument("urls", metavar="URL", nargs="*")
    parser.add_argument("--html", metavar="PAGE", help="a product page saved from your browser (offline)")
    parser.add_argument("--url", metavar="URL", help="the address the --html page came from (default: the one URL "
                        "given beside it, else the page's own \"saved from url=\" line)")
    parser.add_argument("--out", metavar="DIR", help="where to write records (default: DATA/local/seed_ingest)")
    parser.add_argument("--sleep", type=float, default=5.0, metavar="SECONDS", help="pause between pages")
    parser.add_argument("--no-images", action="store_true", help="do not keep the vendor's product photos")
    parser.add_argument("--render", action="store_true",
                        help="load pages in headless Chromium first (pages built by JavaScript; needs playwright)")


def default_out_folder(args):
    return os.path.join(db.data_dir(args.data_dir), "local", "seed_ingest")


def saved_page_address(html_path, url_option, urls, say):
    """(the saved page's address, the URLs still to download) for `--html PAGE` (#290).

    The address is --url, else the one URL given beside --html (the page is that URL, read from the file, not
    downloaded again), else the "saved from url=" line browsers write into the page. Two different addresses for one
    page are an error that names both, not a guess."""
    given = [url for url in urls if url != url_option]

    if not os.path.isfile(html_path):
        hint = ""
        if "garden-try-" in os.path.expanduser("~"):
            # A try shell has a home of its own, so ~/Downloads there is empty (@hesco, 2026-12-17)
            hint = (" In a `garden dev try` shell, ~ is the try's own home (%s): give the page's full path, or "
                    "`export page=~/Downloads/...` before entering the try." % os.path.expanduser("~"))
        raise GardenError("--html %s: no such file.%s" % (html_path, hint))

    if url_option and given:
        raise GardenError("--url %s and %s both name the page in --html %s: which is it?"
                          % (url_option, " ".join(given), html_path))

    if len(given) > 1:
        raise GardenError("--html reads one saved page, but %d URLs were given (%s). Give its address alone, or with "
                          "--url; fetch the others separately." % (len(given), " ".join(given)))

    if url_option:
        return url_option, []

    if given:
        say("Reading %s from the saved page %s (not downloading it)." % (given[0], html_path))
        return given[0], []

    with open(html_path, encoding="utf-8", errors="replace") as page_file:
        saved_from = seedpage.saved_from_url(page_file.read())

    if saved_from:
        say("The saved page says it came from %s." % saved_from)

    return saved_from, []


def fetch(args, out):
    """The paths of the records written."""
    if not args.urls and not args.html:
        return []

    urls = args.urls
    page_address = args.url
    if args.html:
        page_address, urls = saved_page_address(args.html, args.url, args.urls, out.info)

    return seed.fetch_records(urls, args.out or default_out_folder(args), args.sleep, saved_page=args.html,
                              saved_page_url=page_address, use_browser=args.render, say=out.info,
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
