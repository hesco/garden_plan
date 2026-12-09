"""`garden seed fill`: fill BLANK values of varieties made from vendor pages, from their crop's generic profile.

Never overwrites a value. The profile is the crop's '(variety TBD)' row, else crop_reference.json; filled values are
labelled estimated (rule 8). Rows: --variety NAME; else every row made from a vendor listing; --all-rows for all."""
from . import db, model, paths, seed
from .cli import OK, NOTHING

TARGET, NAME, HELP = "seed", "fill", "fill blank variety values from the crop's generic profile"


def add_arguments(parser):
    parser.add_argument("--variety", metavar="NAME", help="only this variety")
    parser.add_argument("--crop", metavar="CROP", help="the crop to take values from, e.g. Carrot")
    parser.add_argument("--all-rows", action="store_true", help="every variety, not only those from vendor pages")


def run(args, out):
    data_folder = db.data_dir(args.data_dir)
    connection = db.connect(data_folder, readonly=args.dry_run)
    try:
        if args.dry_run:
            out.info("Dry run: `seed fill` without --dry-run fills the blanks it can and lists them.")
            return OK
        results = seed.fill_blanks(connection, paths.crop_reference(data_folder), variety=args.variety,
                                   crop=args.crop, all_rows=args.all_rows)
        skipped = model.refresh_unless_no_plan(connection)
    finally:
        connection.close()
    if skipped:
        out.info("Note: %s. The filled values are saved." % skipped)

    filled_any = False
    for variety, profile, filled, still_blank in results:
        if profile is None:
            out.info("%s: no generic profile found; use --crop \"Carrot\" or add the crop to crop_reference.json"
                     % variety)
            continue
        filled_any = filled_any or bool(filled)
        line = "%s: %d blank(s) filled from %s" % (variety, len(filled), profile.described)
        if still_blank:
            line += "; still blank: " + ", ".join(still_blank)
        out.info(line)
    return OK if filled_any else NOTHING
