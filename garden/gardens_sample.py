"""`garden gardens sample [KIND] [YEAR] [started N] [bags N]`: a sample garden in one step (#277), to see what planting a
season might mean before planning your own. KIND is one of spring, summer, fall, winter, four-season, perennial-only
(asked for when not given). `started N`: perennials were planted N years ago, so an established bed shows.
`bags N`: N bags of every planting, to see how much a bigger garden could feed you (#305); the summary gives the
projected harvest either way."""
import datetime
import sys

from . import gardens, lateness, samples
from .cli import OK, ask
from .db import GardenError

TARGET, NAME, HELP = "gardens", "sample", "a sample garden to look at: garden gardens sample fall"


def add_arguments(p):
    p.add_argument("kind", nargs="?", metavar="KIND", help="spring, summer, fall, winter, four-season or perennial-only")
    p.add_argument("words", nargs="*", metavar="YEAR | started N | bags N",
                   help="a year for a seasonal sample (winter 2028: the one ending in March 2028; default: the season "
                        "coming up), perennials planted N years ago (started 3), and/or N bags of every planting "
                        "(bags 6; default 1)")
    p.add_argument("--started", type=int, metavar="N", help="the same as `started N`")
    p.add_argument("--bags", type=int, metavar="N", help="the same as `bags N`")
    p.add_argument("--replace", action="store_true", help="make the sample again (an earlier copy of it is removed)")
    p.add_argument("--report", action="store_true", help="build its report right away (needs Chromium)")


def words_after_kind(a):
    """(year or None, started years, bags) from the words after the kind: a year (`winter 2028`), `started N`
    (N years ago; or --started N) and `bags N` (N bags of every planting; or --bags N), in any order."""
    year = None
    started = a.started or 0
    bags = getattr(a, "bags", None) or 1
    words = [word.lower() for word in a.words]
    while words:
        word = words.pop(0)
        if word.isdigit() and len(word) == 4:
            year = int(word)
        elif word == "started" and words and words[0].isdigit():
            started = int(words.pop(0))
        elif word == "bags" and words and words[0].isdigit():
            bags = int(words.pop(0))
        else:
            raise GardenError("after the kind, give a year (garden gardens sample winter 2028), `started N` "
                              "(garden gardens sample perennial-only started 3) or `bags N` "
                              "(garden gardens sample perennial-only bags 6)")
    return year, started, bags


def choose_kind(a, out):
    """The kind given, or the gardener's pick from the list (an error when nobody is at the terminal to ask)."""
    if a.kind:
        return samples.kind_and_year(a.kind)
    if a.yes or not sys.stdin.isatty():
        raise GardenError("name a sample: %s" % ", ".join(samples.KINDS))
    out.info("Sample gardens:")
    for number, kind in enumerate(samples.KINDS, 1):
        out.info("  %d) %-15s %s" % (number, kind, samples.PURPOSE[kind]))
    number = ask(a, "Which one", 3, int)
    if not 1 <= number <= len(samples.KINDS):
        raise GardenError("sample %d is not listed" % number)
    return samples.KINDS[number - 1], None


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
    if not sample["plantings"]:
        out.info("  Nothing in the curated mix can still feed this %s." % sample["kind"])
    heading = ("one bag each" if sample.get("bags", 1) == 1 else "%d bags each" % sample["bags"]) + ", in planting order"
    name_width = max([len(heading)] + [len(planting.crop) for planting in sample["plantings"]])
    line = "  %-6s %-" + str(name_width) + "s %-11s %-7s %-23s %7s  %s"
    harvest_info = sample.get("harvest") or {}
    unit = "kg" if harvest_info.get("metric") else "lb"
    if sample["plantings"]:
        out.info(line % ("code", heading, "plant", "season", "harvest", unit, "why"))
    for planting in samples.in_planting_order(sample["plantings"]):
        harvest = "%s to %s" % (planting.first_harvest_date, planting.harvest_window_end)
        planted = planting.started_on or planting.action_date
        season = "done" if planting.started_on else samples.season_of(planted) if planted else ""
        code = planting.code or planting.planting_id or ""
        amount = weight(planting.harvest_lb, harvest_info.get("metric")).split()[0] if planting.harvest_lb is not None else ""
        out.info(line % (code, planting.crop, planted, season, harvest, amount, planting.why))
    print_harvest(sample, out)
    print_late(sample, out)
    if sample["too_late"]:
        print_too_late(sample, out)
    if sample.get("outside_season"):
        print_outside_season(sample, out)
    if sample["started_years"]:
        out.info("")
        out.info("  Perennials were planted %d year(s) ago; annuals are planted fresh each year either way."
                 % sample["started_years"])
    name = sample["folder"].rstrip("/").split("/")[-1]
    out.info("")
    example = next((planting.code for planting in sample["plantings"] if planting.code), None)
    if example:
        out.info("Size one by its code: garden --data-dir %s plant bags %s 4   (0 drops it)" % (sample["data"], example))
        out.info("Size them all:        %s" % bigger_command(sample))
    out.info("Next: see it as a report: garden --data-dir %s report build" % sample["data"])
    out.info("      or open it in this shell: garden gardens open %s" % name)


def weight(pounds, metric):
    """'31 lb', or '14 kg' with metric units."""
    if metric:
        return "%.0f kg" % (pounds * 0.45359237) if pounds >= 10 else "%.1f kg" % (pounds * 0.45359237)
    return "%.0f lb" % pounds if pounds >= 10 else "%.1f lb" % pounds


def print_harvest(sample, out):
    """The projected harvest, in the season and in all (#305 Q1: "31 lb in fall; 44 lb in all"), as estimates."""
    harvest = sample.get("harvest")
    if not harvest or not sample["plantings"]:
        return
    each = "one bag each" if sample.get("bags", 1) == 1 else "%d bags each" % sample["bags"]
    if harvest["lb_in_season"] is not None:
        amounts = "%s in %s; %s in all" % (weight(harvest["lb_in_season"], harvest["metric"]), sample["kind"],
                                           weight(harvest["lb"], harvest["metric"]))
    else:
        amounts = weight(harvest["lb"], harvest["metric"])
    out.info("")
    out.info("  Projected harvest at %s: %s." % (each, amounts))
    out.info("    Estimates from each crop's typical yield (the report marks them); the report shows it week by week.")


def bigger_command(sample):
    """The command that makes this sample again with more bags of every planting (#305)."""
    words = ["garden gardens sample", sample["kind"]]
    if sample.get("year"):
        words.append(str(sample["year"]))
    if sample.get("started_years"):
        words.append("started %d" % sample["started_years"])
    bigger = 6 if sample.get("bags", 1) < 6 else sample["bags"] * 2
    words.append("bags %d --replace" % bigger)
    return " ".join(words) + "   (every planting at %d bags)" % bigger


def print_too_late(sample, out):
    """The crops the season will miss because their planting time has passed (@hesco, 2026-12-16; #322: only
    then), in the order they would have fed it, each with its variety's code (for `garden plant enable` another
    season). The dates are when they would have harvested had they been planted on time (2026-12-17)."""
    first, last = sample["season"][0]
    out.info("")
    out.info("  Too late for this %s (%s to %s):" % (sample["kind"], first, last))
    out.info("    their planting time has passed, so they're not in this sample.")
    out.info("    Dates show when they would have harvested, had they been planted on time.")
    out.info("")
    print_left_out(sample["too_late"], out)
    out.info("")
    out.info("  For them, ask for the season after: garden gardens sample %s %d"
             % (sample["kind"], int(str(last)[:4]) + 1))


def print_late(sample, out):
    """The kept plantings whose date has passed, warned (#289 Q2: late but not red stays in the sample, with its
    warning), and the caveat on cover once."""
    late = [planting for planting in samples.in_planting_order(sample["plantings"]) if planting.lateness]
    if not late:
        return

    out.info("")
    for planting in late:
        first, then = lateness.advice(planting.lateness)
        out.info("  WARN %s %s, planted on %s: %s" % (planting.code or "", planting.crop, planting.lateness.due_date,
                                                      first))
        out.info("       %s" % then)
    for line in lateness.caveat_lines("       "):
        out.info(line)


def print_outside_season(sample, out):
    """The crops still in time that harvest before or after the season (#322), apart from the too-late ones:
    "too late" is said only when a planting date has passed. Dates are their usual harvest window."""
    first, last = sample["season"][0]
    out.info("")
    out.info("  Harvests outside this %s (%s to %s):" % (sample["kind"], first, last))
    out.info("    still in time to plant, but they harvest less than a week inside it, so they're not in this sample.")
    out.info("    Dates show their planting nearest the season.")
    out.info("")
    print_left_out(sample["outside_season"], out, with_planting=True)


def print_left_out(plantings, out, with_planting=False):
    """A list of crops left out of a sample: each with its variety's code and harvest dates, in harvest order;
    with_planting adds the date it would be planted; a too-late crop says how late it is (#289)."""
    heading = "variety"
    name_width = max([len(heading)] + [len(planting.crop) for planting in plantings])
    harvest_width = len("2027-01-01 to 2027-01-01")
    line = "  %-6s %-" + str(name_width) + "s %s"
    columns = "%-10s  %s" % ("plant", "harvest") if with_planting else "%-*s  %s" % (harvest_width, "harvest", "late")
    out.info(line % ("code", heading, columns))

    for planting in sorted(plantings, key=lambda left_out: left_out.first_harvest_date or datetime.date.max):
        harvest = ("%s to %s" % (planting.first_harvest_date, planting.harvest_window_end)
                   if planting.first_harvest_date else "")
        if with_planting:
            harvest = "%-10s  %s" % (planting.action_date or "", harvest)
        elif planting.lateness:
            harvest = "%-*s  %s" % (harvest_width, harvest, planting.lateness.label())
        out.info(line % (planting.code or "", planting.crop, harvest.rstrip()))


def planting_lead(sample):
    """The point of a seasonal sample, said first: eating in a season means planting in the seasons before it."""
    counts = samples.planting_seasons(sample["plantings"])
    if not counts:
        return ""
    planted = [planting.started_on or planting.action_date for planting in sample["plantings"]
               if planting.started_on or planting.action_date]
    when = ", ".join("%d in %s" % (count, season) if season != "already in" else "%d already in the ground" % count
                     for season, count in counts.items())
    if sample["season"] and min(planted) == max(planted):
        eat = "To eat in %s, plant on %s" % (sample["kind"], min(planted))
    elif sample["season"]:
        eat = "To eat in %s, plant from %s to %s" % (sample["kind"], min(planted), max(planted))
    else:
        eat = "Planting runs from %s to %s" % (min(planted), max(planted))
    return "  %s: %s." % (eat, when)


def ask_which_year(a, kind, out):
    """When the season asked for is under way, ask whether it's this one or the next (@hesco, 2026-12-16: "ok to
    prompt for the year, if the season for the report is ambiguous"). Without a terminal, or with --yes: the next."""
    under_way = samples.season_under_way(kind)
    if under_way is None:
        return None
    coming = samples.coming_season_year(kind)
    if a.yes or not sys.stdin.isatty():
        return None
    first, last = samples.season_between(kind, under_way)[0]
    out.info("%s %d is under way (%s to %s); most of its planting time has passed." % (kind, under_way, first, last))
    chosen = ask(a, "Which %s: %d (this one) or %d (the next)" % (kind, under_way, coming), coming, int)
    # the next one is the default, named as plainly as when nothing was asked
    return None if chosen == coming else chosen


def run(a, out):
    kind, year_in_kind = choose_kind(a, out)
    year, started, bags = words_after_kind(a)
    year = year or year_in_kind or ask_which_year(a, kind, out)
    sample = samples.make_sample(kind, started, replace=a.replace, borrow_from=borrow_from(), year=year, bags=bags)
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
