"""`garden images search VARIETY [KIND] [--query TEXT]`: open-licence photos on Wikimedia Commons to choose from.

One search, made for you when you run it (not unattended, so not a crawler: see garden/images.py). Prints candidates
with their licence, author and file page; pick one with `garden images add VARIETY KIND URL`. Needs internet."""
from . import images
from .cli import NOTHING, OK

TARGET, NAME, HELP = "images", "search", "open-licence Commons photos to choose from (then garden images add)"


def add_arguments(parser):
    parser.add_argument("variety")
    parser.add_argument("kind", nargs="?", choices=images.KINDS, default="plant")
    parser.add_argument("--query", metavar="TEXT", help="search for this instead (default: the crop and the kind)")


def run(a, out):
    query = a.query or "%s %s" % (images.search_term(a.variety), images.KIND_WORDS[a.kind])
    if a.dry_run:
        out.info("Would search Wikimedia Commons for %r." % query)
        return OK
    candidates = images.search_commons(query, say=out.detail)
    if not candidates:
        out.info("No open-licence photos for %r. Try --query with other words." % query)
        return NOTHING
    out.info("Open-licence photos on Wikimedia Commons for %r (look before you pick: a search can find the wrong "
             "species):" % query)
    for number, candidate in enumerate(candidates, 1):
        out.info("%2d. %s  (%s, %s)" % (number, candidate["title"], candidate["licence"], candidate["author"][:40]))
        out.info("    %s" % candidate["page"])
    out.info('Pick one: garden images add "%s" %s URL' % (a.variety, a.kind))
    return OK
