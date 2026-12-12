"""`garden report log REPORT`: what the garden log adds up to (#154, #206). The same reports as `garden log totals`
and `garden log spending`, filed with the other reports: `garden log` is where entries go in, `garden report` is
where what they add up to comes out.

    garden report log harvests [--by variety|planting|species|season]    (= garden log totals)
    garden report log spending [--by category|vendor|month]              (= garden log spending)

More reports from the log follow in #206 (germination rates, yields against the plan's estimates, ...)."""
import argparse

from . import log_spending, log_totals

TARGET, NAME, HELP = "report", "log", "reports from the garden log: harvests, spending"
FORMATTER = argparse.RawDescriptionHelpFormatter

# report name -> (the module that makes it, one line on what it is)
REPORTS = {"harvests": (log_totals, "harvests added up: by variety, planting, species or season"),
           "spending": (log_spending, "purchases added up: by category, vendor or month")}


def add_arguments(parser):
    reports = parser.add_subparsers(dest="report", metavar="REPORT", required=True)
    for name, (module, help_text) in REPORTS.items():
        report = reports.add_parser(name, help=help_text, description=module.__doc__,
                                    formatter_class=argparse.RawDescriptionHelpFormatter)
        module.add_arguments(report)


def run(a, out):
    return REPORTS[a.report][0].run(a, out)
