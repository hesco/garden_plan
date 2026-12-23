"""`garden seed add URL [URL ...]`: fetch the pages and apply the records in one step (`seed fetch` + `seed apply`)."""
from . import db, seed_apply, seed_fetch
from .cli import OK, ERROR

TARGET, NAME, HELP = "seed", "add", "fetch vendor pages and add the variety in one step"


def add_arguments(parser):
    parser.add_argument("urls", metavar="URL", nargs="*")
    parser.add_argument("--html", metavar="PAGE", help="a product page saved from your browser (offline)")
    parser.add_argument("--url", metavar="URL", help="the address the --html page came from (default: the one URL "
                        "given beside it, else the page's own \"saved from url=\" line)")
    parser.add_argument("--out", metavar="DIR", help="where to write records (default: DATA/local/seed_ingest)")
    parser.add_argument("--sleep", type=float, default=5.0, metavar="SECONDS")
    parser.add_argument("--render", action="store_true", help="load pages in headless Chromium first")
    parser.add_argument("--no-images", action="store_true", help="do not keep the vendor's product photos")
    seed_fetch.add_vendor_option(parser)
    seed_apply.add_apply_options(parser)


def run(args, out):
    if args.dry_run:
        out.info("Would read %d page(s) and apply them." % (len(args.urls) + (1 if args.html else 0)))
        return OK

    out_folder = args.out or seed_fetch.default_out_folder(args.data_dir)
    record_paths = seed_fetch.fetch(args.urls, out_folder, args.sleep, saved_page=args.html, saved_page_url=args.url,
                                    use_browser=args.render, with_images=not args.no_images, progress=out.info,
                                    vendor_domains=seed_fetch.known_domains(args.data_dir),
                                    new_vendor=args.new_vendor)
    if not record_paths:
        out.err("Nothing read, so nothing to apply.")
        return ERROR

    applied = seed_apply.apply_record_files(db.data_dir(args.data_dir), record_paths, args.name, args.base, args.update)
    seed_apply.print_applied(applied, out)
    return OK
