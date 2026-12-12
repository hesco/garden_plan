"""`garden gardens forget NAME`: take a garden out of your list (#211). Its folder and plan are left as they are."""
from . import gardens
from .cli import OK, confirm

TARGET, NAME, HELP = "gardens", "forget", "take a garden out of your list (its folder and plan stay)"


def add_arguments(p):
    p.add_argument("name", metavar="NAME", help="a garden from garden gardens list")


def run(a, out):
    if not confirm(a, out, "Take %s out of your gardens (its folder stays)" % a.name):
        return 3
    folder = gardens.forget(a.name)
    out.info("ok    %s is out of your list; its folder is untouched: %s (garden gardens add brings it back)"
             % (a.name, folder))
    return OK
