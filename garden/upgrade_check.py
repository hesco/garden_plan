"""`garden upgrade check`: is there a newer version of garden (upgrade.check)? Never fails for want of a network."""
from . import upgrade
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'upgrade', 'check', 'is there a newer version of garden? (the latest; --all-versions for each)'


def add_arguments(p):
    p.add_argument("--all-versions", action="store_true", help="list every newer version, not only the latest")
    p.add_argument("--source", metavar="URL_OR_PATH",
                   help="where to look for newer tags (default: $%s, else this checkout's origin)"
                        % upgrade.SOURCE_VARIABLE)
    p.add_argument("--timeout", type=float, default=upgrade.TIMEOUT_SECONDS, metavar="SECONDS",
                   help="how long to wait for an answer (default %(default)s)")


def run(a, out):
    found = upgrade.check(all_versions=a.all_versions, source=a.source, timeout=a.timeout)
    out.info("You run garden %s (%s)." % (found["current"], describe_kind(found)))

    if not found["checked"]:
        out.info("WARN  " + found["note"])
        return OK                       # rule 9: a check that couldn't run is a warning, not an error

    if not found["newer"]:
        out.info("You have the latest version.")
        return NOTHING

    if a.all_versions:
        out.info("Newer versions, oldest first:")
        for tag in found["newer"]:
            out.info("  " + tag)
    out.info("The latest is %s. Before upgrading: garden upgrade backup" % found["latest"])
    return OK


def describe_kind(found):
    if found["kind"] == "git":
        return "a git checkout; newer tags from %s" % found["source"] if found["source"] else "a git checkout"
    return "installed as a %s" % found["kind"]
