"""`garden config get KEY`: one setting's value (exit 3 when it is not set)."""
from . import config
from .db import GardenError
from .cli import OK, NOTHING

TARGET, NAME, HELP = "config", "get", "print one setting"


def add_arguments(p):
    p.add_argument("key", metavar="KEY", help="e.g. plan.year, site.zone, growing.bag_sizes")


def run(a, out):
    if a.key not in config.KEYS:
        raise GardenError("unknown setting %r; `garden config show --all` lists them" % a.key)
    _, data = config.locate(a.data_dir)
    v = config.get(data, a.key)
    if v is None:
        return NOTHING
    print(", ".join(str(x) for x in v) if isinstance(v, list) else v)
    return OK
