"""`garden learn add URL --title ... --description ... --by NAME --crop kale ...`: add a resource to the library (#106).

You choose the link and write the description for garden (never paste the creator's text); garden fetches nothing
(rule 7). File it under one or more subjects; each option can be given more than once."""
from . import db, learning
from .cli import OK

TARGET, NAME, HELP = "learn", "add", "add a video or article you chose to the library"


def add_arguments(parser):
    parser.add_argument("url")
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", required=True, help="what it teaches, in your own words")
    parser.add_argument("--by", required=True, dest="reviewed_by", help="who wrote the description and reviewed it")
    parser.add_argument("--source", help="channel, site or author")
    parser.add_argument("--minutes", type=float, help="length in minutes")
    parser.add_argument("--language", default="en")
    for kind in learning.KINDS:
        parser.add_argument("--" + kind, action="append", default=[], metavar=kind.upper(),
                            help="file it under this %s (repeatable)" % kind)


def run(args, out):
    filed_under = [(kind, value) for kind in learning.KINDS for value in getattr(args, kind)]
    if args.dry_run:
        out.info("Would add %r, filed under %s." % (args.title, ", ".join("%s %s" % item for item in filed_under)))
        return OK
    connection = db.connect(db.data_dir(args.data_dir))
    try:
        resource_id = learning.add_resource(connection, args.url, args.title, args.description, args.reviewed_by,
                                            filed_under, source=args.source, length_minutes=args.minutes,
                                            language=args.language)
    finally:
        connection.close()
    out.info("Added %s. `garden data dump` writes it to data/learning/ for review." % resource_id)
    return OK
