"""`garden gardens sample [KIND] [started N]`: a sample garden in one step (#277), to see what planting a season might
mean before planning your own. KIND is one of spring, summer, fall, winter, four-season, perennial-only (asked for
when not given). `started N`: perennials were planted N years ago, so an established bed shows."""
import sys

from . import gardens, samples
from .cli import OK, ask
from .db import GardenError

TARGET, NAME, HELP = "gardens", "sample", "a sample garden to look at: garden gardens sample fall"


def add_arguments(p):
    p.add_argument("kind", nargs="?", metavar="KIND", help="spring, summer, fall, winter, four-season or perennial-only")
    p.add_argument("words", nargs="*", metavar="started N", help="perennials planted N years ago: started 3")
    p.add_argument("--started", type=int, metavar="N", help="the same as `started N`")
    p.add_argument("--replace", action="store_true", help="make the sample again (an earlier copy of it is removed)")
    p.add_argument("--report", action="store_true", help="build its report right away (needs Chromium)")


def started_years(a):
    """N from `started N` or --started N; 0 when neither is given."""
    if a.started is not None:
        return a.started
    if not a.words:
        return 0
    if len(a.words) != 2 or a.words[0].lower() != "started" or not a.words[1].isdigit():
        raise GardenError("after the kind, say `started N` (N years ago), e.g. garden gardens sample perennial-only "
                          "started 3")
    return int(a.words[1])


def choose_kind(a, out):
    """The kind given, or the gardener's pick from the list (an error when nobody is at the terminal to ask)."""
    if a.kind:
        return samples.kind_name(a.kind)
    if a.yes or not sys.stdin.isatty():
        raise GardenError("name a sample: %s" % ", ".join(samples.KINDS))
    out.info("Sample gardens:")
    for number, kind in enumerate(samples.KINDS, 1):
        out.info("  %d) %-15s %s" % (number, kind, samples.PURPOSE[kind]))
    number = ask(a, "Which one", 3, int)
    if not 1 <= number <= len(samples.KINDS):
        raise GardenError("sample %d is not listed" % number)
    return samples.KINDS[number - 1]


def borrow_from():
    """The garden whose site the sample uses: the one a command here would use, if there is one."""
    try:
        return gardens.which()["folder"]
    except GardenError:
        return None


def print_sample(sample, out):
    out.info("ok    %s: %s" % (sample["name"], sample["purpose"]))
    out.info("      %s" % sample["folder"])
    if sample["season"]:
        out.info("      aims at %s" % ", and ".join("%s to %s" % season for season in sample["season"]))
    if sample["borrowed_from"]:
        out.info("      planned for the site of %s" % sample["borrowed_from"])
    else:
        out.info("      planned for the example site (Lawrence, KS); make your own garden for yours: garden init")
    out.info("")
    lead = planting_lead(sample)
    if lead:
        out.info(lead)
        out.info("")
    heading = "one bag each, in planting order"
    name_width = max([len(heading)] + [len(planting.crop) for planting in sample["plantings"]])
    line = "  %-6s %-" + str(name_width) + "s %-11s %-7s %-23s %s"
    out.info(line % ("code", heading, "plant", "season", "harvest", "why"))
    for planting in samples.in_planting_order(sample["plantings"]):
        harvest = "%s to %s" % (planting.first_harvest_date, planting.harvest_window_end)
        planted = planting.started_on or planting.action_date
        season = "started" if planting.started_on else samples.season_of(planted) if planted else ""
        code = planting.code or planting.planting_id or ""
        out.info(line % (code, planting.crop, planted, season, harvest, planting.why))
    if sample["started_years"]:
        out.info("")
        out.info("  Perennials were planted %d year(s) ago; annuals are planted fresh each year either way."
                 % sample["started_years"])
    name = sample["folder"].rstrip("/").split("/")[-1]
    out.info("")
    example = next((planting.code for planting in sample["plantings"] if planting.code), None)
    if example:
        out.info("Size one by its code: garden --data-dir %s plant bags %s 4   (0 drops it)" % (sample["data"], example))
    out.info("Next: see it as a report: garden --data-dir %s report build" % sample["data"])
    out.info("      or open it in this shell: garden gardens open %s" % name)


def planting_lead(sample):
    """The point of a seasonal sample, said first: eating in a season means planting in the seasons before it."""
    counts = samples.planting_seasons(sample["plantings"])
    if not counts:
        return ""
    planted = [planting.started_on or planting.action_date for planting in sample["plantings"]
               if planting.started_on or planting.action_date]
    when = ", ".join("%d in %s" % (count, season) if season != "already in" else "%d already in the ground" % count
                     for season, count in counts.items())
    if sample["season"]:
        eat = "To eat in %s, plant from %s to %s" % (sample["kind"], min(planted), max(planted))
    else:
        eat = "Planting runs from %s to %s" % (min(planted), max(planted))
    return "  %s: %s." % (eat, when)


def run(a, out):
    kind = choose_kind(a, out)
    sample = samples.make_sample(kind, started_years(a), replace=a.replace, borrow_from=borrow_from())
    print_sample(sample, out)
    if a.report:
        return build_report(a, sample, out)
    return OK


def build_report(a, sample, out):
    """`garden report build` on the sample, with report build's own defaults."""
    import argparse
    from . import report_build
    parser = argparse.ArgumentParser()
    report_build.add_arguments(parser)
    build = parser.parse_args([])
    for name, value in vars(a).items():
        if not hasattr(build, name):
            setattr(build, name, value)
    build.data_dir = sample["data"]
    return report_build.run(build, out)
