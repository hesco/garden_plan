"""`garden learn check`: are the library's links still alive? (#106)

One request per link, robots.txt honoured, a pause between them (rule 7): run it when you want to know, not on a
schedule. Moved links are reported with their new address; nothing is changed for you."""
from . import db, learning, webfetch
from .cli import OK, PROBLEMS

TARGET, NAME, HELP = "learn", "check", "check the library's links: ok, moved or gone"


def add_arguments(parser):
    parser.add_argument("--sleep", type=float, default=2.0, metavar="SECONDS", help="pause between links")


def run(args, out):
    connection = db.connect(db.data_dir(args.data_dir), readonly=True)
    try:
        if args.dry_run:
            out.info("Would check %d link(s)." % len(learning.all_resources(connection)))
            return OK
        checks = learning.check_links(connection, webfetch.link_status, webfetch.allowed, args.sleep)
    finally:
        connection.close()

    if not checks:
        out.info("The library is empty: `garden learn add URL ...`.")
        return OK
    for check in checks:
        out.info("%-11s %s  %s" % (check.state, check.resource.title, check.resource.url))
        if check.state != "ok":
            out.info("            %s" % check.detail)
    problems = [check for check in checks if check.state in ("gone", "moved", "failed")]
    out.info("%d link(s) checked, %d to look at." % (len(checks), len(problems)))
    return PROBLEMS if problems else OK
