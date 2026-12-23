"""`garden seed fetch URL [URL ...]`: read seed-vendor product pages into records you can check before applying.

Records go to DATA/local/seed_ingest/<site-product>.json, with the page beside them. Each says what it found and what it
did not (`found` / `NOT found`); edit a record only to correct the parser. Up to 3 of the vendor's product photos are
kept in DATA/local/seed_ingest/images/ (--no-images: none); they are the vendor's, for your own plan.

garden identifies itself honestly, obeys robots.txt, waits --sleep seconds between pages and does not work around sites
that refuse automated requests: save such a page from your browser and pass it with --html PAGE --url URL. A page saved
with its images (PAGE_files/) gives its photos without a download.

garden downloads only from the seed vendors your garden knows (`garden seed fetch` lists them when it meets another
site); --new-vendor reads a site that isn't one yet, and applying its record adds it (#442). A page saved with --html
is read whatever its address: nothing is downloaded."""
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
    add_vendor_option(parser)


def add_vendor_option(parser):
    parser.add_argument("--new-vendor", action="store_true",
                        help="read sites that aren't among your seed vendors yet; applying the record adds the vendor")


def known_domains(data_dir=None):
    """The garden's vendors' web domains (seed_vendors)."""
    connection = db.connect(db.data_dir(data_dir), readonly=True)
    try:
        return seed.known_vendor_domains(connection)
    finally:
        connection.close()


def refuse_unknown_vendors(urls, domains, new_vendor):
    """Raise GardenError naming the addresses on sites that aren't known vendors, unless new_vendor (#442).

    A server built on garden (`garden serve`, the hosted service) leaves new_vendor off, so a request can never make
    it download an address of the requester's choosing."""
    if new_vendor:
        return
    unknown = seed.unknown_vendor_urls(urls, domains)
    if not unknown:
        return
    sites = sorted({seed.site_of(url) or url for url in unknown})
    raise GardenError("%s %s not among your seed vendors, so nothing was downloaded. If %s a seed vendor, read it "
                      "with --new-vendor (applying the record adds the vendor):\n    garden seed fetch --new-vendor %s"
                      "\nKnown vendors: %s"
                      % (", ".join(sites), "is" if len(sites) == 1 else "are", "it is" if len(sites) == 1 else
                         "they are", " ".join(unknown), ", ".join(sorted(domains)) or "none yet"))


def default_out_folder(data_dir=None):
    """DATA/local/seed_ingest of the garden in use (data_dir: the --data-dir given, if any)."""
    return os.path.join(db.data_dir(data_dir), "local", "seed_ingest")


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


def fetch(urls, out_folder, pause_seconds=5.0, saved_page=None, saved_page_url=None, use_browser=False,
          with_images=True, progress=None, vendor_domains=None, new_vendor=False):
    """Read product pages (or a page saved from a browser) into records; returns the paths of the records written,
    none when there was nothing to read. progress(line) hears what happens, page by page (default: nothing).
    A saved page's address comes from saved_page_url, a URL given beside it, or the page itself (#290).
    vendor_domains: the sites URLs may be downloaded from (seed.known_vendor_domains); new_vendor lifts that (#442)."""
    if not urls and not saved_page:
        return []

    say = progress or (lambda line: None)
    if saved_page:
        saved_page_url, urls = saved_page_address(saved_page, saved_page_url, urls, say)

    refuse_unknown_vendors(urls, vendor_domains or set(), new_vendor)

    return seed.fetch_records(urls, out_folder, pause_seconds, saved_page=saved_page, saved_page_url=saved_page_url,
                              use_browser=use_browser, say=say, with_images=with_images)


def run(args, out):
    out_folder = args.out or default_out_folder(args.data_dir)
    if args.dry_run:
        out.info("Would read %d page(s) into %s." % (len(args.urls) + (1 if args.html else 0), out_folder))
        return OK

    paths = fetch(args.urls, out_folder, args.sleep, saved_page=args.html, saved_page_url=args.url,
                  use_browser=args.render, with_images=not args.no_images, progress=out.info,
                  vendor_domains=known_domains(args.data_dir), new_vendor=args.new_vendor)
    if not paths:
        out.err("Nothing read: give one or more URLs, or --html PAGE --url URL.")
        return ERROR
    out.info("Next: check the records, then `garden seed apply %s`." % " ".join(paths))
    return OK
