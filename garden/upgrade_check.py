"""`garden upgrade check`: is there a newer version of garden (upgrade.check)? Never fails for want of a network."""
from . import config, upgrade
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'upgrade', 'check', 'is there a newer version of garden? (the latest; --all-versions for each)'


def add_arguments(p):
    p.add_argument("--all-versions", action="store_true", help="list every newer version, not only the latest")
    p.add_argument("--channel", choices=sorted(upgrade.CHANNELS),
                   help="which versions count (default: upgrade.channel in garden.toml, else %s)" % upgrade.DEFAULT_CHANNEL)
    p.add_argument("--no-notes", action="store_true", help="leave out the release notes and pull requests")
    p.add_argument("--source", metavar="URL_OR_PATH",
                   help="where to look for newer versions (default: $%s, else this checkout's origin, else GitHub)"
                        % upgrade.SOURCE_VARIABLE)
    p.add_argument("--timeout", type=float, default=upgrade.TIMEOUT_SECONDS, metavar="SECONDS",
                   help="how long to wait for an answer (default %(default)s)")


def run(a, out):
    channel = a.channel or setting(a, "upgrade.channel", upgrade.DEFAULT_CHANNEL)
    found = upgrade.check(all_versions=a.all_versions, source=a.source, channel=channel, notes=not a.no_notes,
                          timeout=a.timeout)
    upgrade.save_answer(found)
    out.info("You run garden %s (%s; channel %s)." % (found["current"], describe_kind(found), found["channel"]))

    if not found["checked"]:
        out.info("WARN  " + found["note"])
        return OK                       # rule 9: a check that couldn't run is a warning, not an error

    if not found["newer"]:
        out.info("You have the latest version.")
        return NOTHING

    for entry in found["notes"]:
        print_notes(entry, out)
    if a.all_versions and not found["notes"]:
        out.info("Newer versions, oldest first:")
        for tag in found["newer"]:
            out.info("  " + tag)
    out.info("The latest is %s. Before upgrading: garden upgrade backup" % found["latest"])
    return OK


def print_notes(entry, out):
    """One newer version: its release notes, the diff against the version before it, and its pull requests."""
    out.info("")
    out.info("%s: release notes" % entry["version"])
    for line in (entry["notes"] or "(none written)").splitlines():
        out.info("  " + line)
    if entry["diff_url"]:
        out.info("  [diff against the previous version] " + entry["diff_url"])
    for pull in entry["pulls"]:
        out.info("    * #%d %s%s" % (pull["number"], pull["title"], "  " + pull["url"] if pull["url"] else ""))


def setting(a, key, default):
    """A garden.toml setting, or its default outside a garden: the check works anywhere (rule 9)."""
    try:
        _, data = config.locate(a.data_dir)
    except Exception:
        return default
    return config.get(data, key, default)


def describe_kind(found):
    if found["kind"] == "git":
        return "a git checkout; newer tags from %s" % found["source"] if found["source"] else "a git checkout"
    if found["kind"] == "tarball":
        return "installed from a tarball; newer releases from %s" % found["source"]
    return "installed as a %s" % found["kind"]
