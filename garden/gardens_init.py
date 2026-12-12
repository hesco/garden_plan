"""`garden gardens init NAME|DIR`: make a garden, and put it in your list (#211). The same as `garden init`, which
stays as its short form; every option of `garden init` works here."""
from . import init

TARGET, NAME, HELP = "gardens", "init", "make a garden (the same as garden init): garden gardens init backyard"


def add_arguments(p):
    init.add_arguments(p)


def run(a, out):
    return init.run(a, out)
