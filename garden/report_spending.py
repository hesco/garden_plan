"""`garden report spending`: what you've spent on the garden, from the log's purchases (#154): the same report as
`garden log spending`, filed with the other reports. (`garden log` is where entries go in; `garden report` is where
what they add up to comes out, #206.)"""
from . import log_spending

TARGET, NAME, HELP = "report", "spending", "purchases added up: by category, vendor or month (= garden log spending)"
__doc__ = __doc__ + "\n\n" + log_spending.__doc__


def add_arguments(parser):
    log_spending.add_arguments(parser)


def run(a, out):
    return log_spending.run(a, out)
