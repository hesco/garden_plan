"""`garden config set KEY VALUE`: change one setting in garden.toml (validated; --dry-run shows it only).

The plan's Settings dates (anchors, winter stalls) are written by `garden init`; changing plan.year or a frost date
here records the new value but does not move the plan yet (see the note it prints)."""
from . import config
from .cli import OK, NOTHING

TARGET, NAME, HELP = "config", "set", "change one setting (validated)"
PLAN_KEYS = {"plan.year", "site.last_spring_frost", "site.first_fall_frost", "site.latitude"}


def add_arguments(p):
    p.add_argument("key", metavar="KEY")
    p.add_argument("value", metavar="VALUE", help="lists: comma-separated, e.g. 5,7,10")


def run(a, out):
    path, data = config.locate(a.data_dir)
    new = config.convert(a.key, a.value)
    old = config.get(data, a.key)
    if old == new:
        out.info("%s is already %s." % (a.key, config._val(new)))
        return NOTHING
    out.info("%s: %s -> %s" % (a.key, config._val(old) if old is not None else "(not set)", config._val(new)))
    if a.dry_run:
        return OK
    config.write(path, config.set_(data, a.key, new))
    if a.key in PLAN_KEYS:
        out.info("Note: the plan's Settings dates are not recalculated from this yet; `garden init` writes them for a new garden.")
    return OK
