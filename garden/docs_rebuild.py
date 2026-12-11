"""`garden docs rebuild`: write the Usage pages from garden's own --help and docs/app/templates/ (#172).

docs/app/Usage.md, docs/app/Usage.options.md and docs/app/Usage.garden.<target>.md begin with what `garden ... --help` prints, so the
pages can't drift from the code; the narrative comes from a template per page. Edit a template (or a command's help
in its module), then rebuild. --check compares without writing: exit 4 when a page is out of date, as `garden doctor`
does for a problem found. Pages built with another Python may differ in layout alone (argparse changes between
versions); --check says so rather than calling them wrong.
"""
from . import docs, paths
from .cli import OK, PROBLEMS

TARGET, NAME, HELP = "docs", "rebuild", "write the Usage pages from --help and their templates"


def add_arguments(parser):
    parser.add_argument("--check", action="store_true",
                        help="compare the pages with a fresh build, change nothing; exit 4 if any is out of date")


def run(a, out):
    root = paths.code_root()
    result = docs.rebuild(root, check=a.check or a.dry_run)

    for page in result["no_template"]:
        out.info("WARN  no template for %s: its --help alone (add docs/app/templates/%s.in)" % (page, page.split("/")[-1]))

    if a.check or a.dry_run:
        for page in result["stale"]:
            out.info("out of date: %s" % page)
        if result["stale"] and result["other_python"]:
            out.info("WARN  the pages were built with Python %s, this is %s: argparse's layout differs between versions, "
                     "so the difference may be layout alone" % (result["other_python"], docs.python_version()))
            return OK
        if result["stale"]:
            out.info("FAIL  %d of %d page(s) out of date: run `garden docs rebuild`."
                     % (len(result["stale"]), len(result["stale"]) + len(result["unchanged"])))
            return PROBLEMS
        out.info("ok    all %d pages are up to date." % len(result["unchanged"]))
        return OK

    for page in result["written"]:
        out.info("wrote %s" % page)
    out.info("%d page(s) written, %d unchanged." % (len(result["written"]), len(result["unchanged"])))
    return OK
