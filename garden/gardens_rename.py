"""`garden gardens rename NAME "New name"`: change a garden's name as written, and its name in your list (#211).
Its folder stays where it is, so nothing that points at it breaks."""
from . import gardens
from .cli import OK

TARGET, NAME, HELP = "gardens", "rename", "change a garden's name (its folder stays where it is)"


def add_arguments(p):
    p.add_argument("name", metavar="NAME", help="a garden from garden gardens list")
    p.add_argument("new_name", metavar="NEW_NAME", help="its new name, as you'd write it")


def run(a, out):
    listed_as = gardens.rename(a.name, a.new_name)
    out.info('ok    renamed "%s"; in your list as %s' % (a.new_name, listed_as))
    return OK
