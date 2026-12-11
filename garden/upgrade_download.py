"""`garden upgrade download [--version V] [--source S]`: get a version of garden without installing it (#151).

A checkout fetches the version's tag; a tarball install downloads the release into ~/.cache/garden/downloads and
checks it against the release's SHA256SUMS (#151 Q7). A Debian package's upgrades are apt's."""
from . import config, upgrade, upgrading
from .cli import OK, NOTHING

TARGET, NAME, HELP = 'upgrade', 'download', "get a newer version (default the latest) without installing it"


def add_arguments(p):
    p.add_argument("--version", metavar="V", help="the version to get (default: the latest newer one)")
    p.add_argument("--source", metavar="URL_OR_PATH", help="where to get it (default: as garden upgrade check)")


def channel_setting(a):
    try:
        _, settings = config.locate(getattr(a, "data_dir", None))
    except Exception:
        settings = {}
    return config.get(settings, "upgrade.channel", upgrade.DEFAULT_CHANNEL)


def run(a, out):
    planned = upgrading.plan(a.version, a.source, channel_setting(a))
    if not planned["target"] or planned["direction"] == "none":
        out.info(planned["why"] or planned["note"])
        return NOTHING
    if a.dry_run:
        out.info("Would download garden %s (%s) from %s." % (planned["target"], planned["kind"], planned["source"]))
        return OK

    got = upgrading.download(planned["target"], planned["kind"], planned["source"])
    out.info("ok    garden %s: %s" % (planned["target"], got["where"]))
    if got["verified"] is None and got["note"]:
        out.info("WARN  " + got["note"])
    elif got["verified"]:
        out.info("ok    " + got["note"])
    out.info("Nothing is installed. `garden upgrade install --version %s` installs it." % planned["target"])
    return OK
