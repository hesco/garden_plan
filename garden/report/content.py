"""What the report says, as plain data: sections, tables and chart series (#56, phase 2).

Nothing here draws or prints. Every number comes from the database and garden.model, so the PDF (render.py) and a
future GUI (#25) show the same report from the same functions:

    from garden.report import content
    report = content.report_content(connection, data_folder)
    report.budget.bag_table.rows            # [{"bag_size_gal": 5, "peak_bags_in_use": 13, ...}, ...]

Tables carry raw values and a format per column ("usd", "lb", "date", ...); the renderer formats them.
"""
import dataclasses
import datetime
import os
import re

from .. import lateness, model
from ..model import daylight, gaps
from ..model import inputs as plan_inputs
from ..model.numbers import number_or_zero, round_half_away_from_zero

START_INDOORS = "start indoors"
PRICE_CHANNELS = (                         # (key, label)
    ("wholesale", "Wholesale"),
    ("retail", "Retail"),
    ("farmers_market", "Farmers market"),
)
STEP_NAMES = {                             # row_type: what the gardener does
    "start indoors": "start seed indoors",
    "transplant": "transplant into bag",
    "direct sow": "direct sow in bag",
}
STATUS_LABELS = {                          # Plantings status: label on an enabled row
    "seeded": "SEEDED", "transplanted": "TRANSPLANTED", "direct-sown": "DIRECT-SOWN", "harvesting": "HARVESTING",
    "done": "DONE", "in ground": "IN GROUND", "in-ground": "IN GROUND",
}
PHOTO_KINDS = (("seedling", "Young plant, first true leaves"), ("plant", "Mature plant"), ("edible", "Edible part"))


# ----------------------------------------------------------------------------------------------- data shapes
@dataclasses.dataclass
class Column:
    key: str
    label: str
    format: str = "text"        # text, count, number, lb, usd, usd0, date, percent, cu_ft


@dataclasses.dataclass
class Table:
    columns: list               # [Column]
    rows: list                  # [dict] keyed by Column.key
    totals: dict = None         # a last row, same keys (optional)
    row_classes: list = None    # a style hint per row ("enabled", "disabled", "warning"), or None


@dataclasses.dataclass
class Chart:
    title: str
    weeks: list                 # [date] week starts
    series: dict                # {name: [value per week]}, drawn stacked in this order
    y_label: str


@dataclasses.dataclass
class HarvestChart:
    """Bags in use and projected harvest on one chart (#274), harvest stacked with perennials at the base (#279)."""
    title: str
    weeks: list                 # [date] week starts
    perennial_lb: list          # [lb per week] from perennials (and tender perennials kept over winter)
    annual_lb: list             # [lb per week] from annuals
    bags: list                  # [bags in use per week]
    hungry_runs: list           # [(first day, last day, "gap" or "lean")]: shaded behind the bars (#119)
    lag_note: str               # "harvest follows bags in use by about N weeks", an estimate (#274 Q4)
    counted_note: str = ""      # the tender perennials counted as annuals by default (#279 Q3)


@dataclasses.dataclass
class DaylightChart:
    """Day length across the plan's span at the garden's latitude (#169), with the dates that shape the season."""
    title: str
    latitude: float
    days: list                  # [date], one per day
    hours: list                 # [hours of daylight], one per day
    frosts: list                # [(label, date)]: the frost anchors in the span
    stalls: list                # [(first day, last day)]: the winter slow-down windows on Settings
    note: str
    subtitle: str = ""          # "for latitude: 33.5 degrees North."
    short_days: str = ""        # what days under SHORT_DAY_HOURS mean for this garden
    correction: str = ""        # how to fix the latitude if it is wrong


@dataclasses.dataclass
class Fact:
    label: str
    value: str
    note: str = ""
    estimate: bool = False      # rule 8: shown orange italic


@dataclasses.dataclass
class CoverPage:
    title: str
    kicker: str
    subtitle: str
    generated: datetime.datetime
    source: str
    facts: list                 # [Fact]
    warnings: list              # [str]
    footnote: str
    harvest_chart: HarvestChart = None    # bags in use and projected harvest (#274)


@dataclasses.dataclass
class BudgetSection:
    intro: str
    bag_table: Table
    summary: list               # [Fact]
    value_table: Table
    value_note: str
    week_table: Table
    charts: list                # [Chart]
    hungry_gaps: list = dataclasses.field(default_factory=list)   # [gaps.GapRun] (#119)


@dataclasses.dataclass
class WeeklySection:
    intro: str
    week_table: Table
    summary: list               # [Fact]
    note: str


@dataclasses.dataclass
class PlantingsSection:
    intro: str
    attention: str
    table: Table


@dataclasses.dataclass
class TextBlock:
    heading: str                # "" for the opening paragraphs
    paragraphs: list            # [str]
    table: Table = None


@dataclasses.dataclass
class VarietyPage:
    variety: str
    summary: str
    boxes: list                 # [(title, [(label, value)])]
    photos: list                # [{"file", "caption", "credit"}]
    harvest_chart: Chart
    harvest_totals: dict        # {"enabled_lb", "all_lb"}
    value_table: Table
    value_has_placeholder: bool
    value_per_soil_gallon: dict  # {"farmers_market", "wholesale", "retail", "soil_gal"} or None
    growing_notes: str
    plantings: Table
    bags_enabled: float
    value_enabled: dict         # {channel: US$}


@dataclasses.dataclass
class Report:
    title: str                  # "2027 Grow-Bag Garden Plan"
    year: int
    cover: CoverPage
    budget: BudgetSection
    shopping: object            # garden.model.shopping.ShoppingList (#72)
    settings: list              # [TextBlock]
    daylight: DaylightChart
    varieties: list             # [VarietyPage]
    read_me: list               # [TextBlock]
    columns: list               # [TextBlock]
    plantings: PlantingsSection
    weekly: WeeklySection


# ----------------------------------------------------------------------------------------------- the report
def report_content(connection, data_folder, photo_folder=None, vendor_photos=None, template_workbook=None, now=None):
    """The whole report as data. vendor_photos: {variety: [{"file", "vendor", "credit"}]} or None (left out);
    photo_folder: plant photos from `garden images add` / `fetch` (<slug>/seedling.jpg, credits.json), or None;
    template_workbook: where the Read me and Columns texts come from (default DATA/templates/workbook.ods)."""
    inputs = plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    plan = PlanView(inputs, results, connection)
    plan.data_folder = data_folder
    now = now or datetime.datetime.now().astimezone()
    plan.late = lateness.plan_lateness(inputs.plantings, results.plantings, now.date())
    year = plan_year(inputs.settings)
    title = "%d Grow-Bag Garden Plan" % year
    template_workbook = template_workbook or default_template_workbook(data_folder)
    texts = workbook_texts(template_workbook, plan_text_replacements(connection, data_folder))

    return Report(
        title=title,
        year=year,
        cover=cover_page(plan, title, data_folder, now, garden_settings(data_folder)),
        budget=budget_section(plan),
        shopping=shopping_section(plan, data_folder),
        settings=settings_blocks(connection, results),
        daylight=daylight_chart(plan, garden_settings(data_folder)),
        varieties=variety_pages(plan, photo_folder, vendor_photos or {}),
        read_me=texts.get("Read me", []),
        columns=texts.get("Columns", []),
        plantings=plantings_section(plan),
        weekly=weekly_section(plan),
    )


def garden_settings(data_folder):
    """The garden's garden.toml settings ({} for a data folder without one): zone, latitude, place."""
    from .. import plantexts
    return plantexts.garden_toml(data_folder)


def site_value(settings, key):
    """A [site] setting, or its default when the garden has none (a data folder made by import-ods alone)."""
    from .. import config
    value = config.get(settings, key)
    return config.KEYS[key][1] if value in (None, "") else value


def default_template_workbook(data_folder):
    """The garden's own workbook template, else the one shipped with the program (a data folder made by
    `garden data import-ods` alone has no templates/)."""
    from .. import paths
    own = os.path.join(data_folder, "templates", "workbook.ods")
    return own if os.path.exists(own) else os.path.join(paths.shipped_data(), "templates", "workbook.ods")


def plan_year(settings):
    """The growing year the plan is for: the year of its first last-spring-frost anchor (LSF27 -> 2027)."""
    spring_frosts = sorted(day for name, day in settings.anchor_dates.items() if name.upper().startswith("LSF") and day)
    if spring_frosts:
        return spring_frosts[0].year
    return min(day for day in settings.anchor_dates.values() if day).year + 1


class PlanView:
    """Each planting's inputs and calculated values side by side, with the queries every section asks."""

    def __init__(self, inputs, results, connection):
        self.inputs = inputs
        self.results = results
        self.connection = connection
        self.rows = [dict(calculated, **planting) for planting, calculated in zip(inputs.plantings, results.plantings)]
        # [lateness.Lateness] of the enabled plantings whose date has passed (#289); report_content fills it in
        self.late = []
        for row in self.rows:
            row["bags_to_plant"] = number_or_zero(row["bags_to_plant"])
            row["enabled"] = row["bags_to_plant"] > 0

    def enabled(self):
        return [row for row in self.rows if row["enabled"]]

    def bagged(self, rows=None):
        """Rows that put something in a bag: everything but the indoor seed-starting rows."""
        return [row for row in (self.rows if rows is None else rows) if row["row_type"] != START_INDOORS]

    def market_sources(self):
        """{variety: {channel: where the price came from}} from the market_prices table."""
        sources = {}
        query = "SELECT variety, wholesale_source, retail_source, farmers_market_source FROM market_prices"
        for variety, wholesale, retail, farmers_market in self.connection.execute(query):
            sources[variety] = {"wholesale": wholesale or "", "retail": retail or "",
                                "farmers_market": farmers_market or ""}
        return sources


# ----------------------------------------------------------------------------------------------- cover
def cover_page(plan, title, data_folder, now, settings=None):
    zone = str(site_value(settings or {}, "site.zone"))
    enabled = plan.enabled()
    bagged_enabled = plan.bagged(enabled)
    anchors = plan.inputs.settings.anchor_dates
    return CoverPage(
        title=title,
        kicker="USDA zone %s · grow-bag garden" % zone,
        subtitle="Planting schedule, budget and variety guide",
        generated=now,
        source=os.path.join(data_folder, "local", "garden.sqlite"),
        facts=at_a_glance(plan, enabled, bagged_enabled, anchors),
        harvest_chart=bags_and_harvest_chart(plan),
        warnings=example_site_warning(settings) + cover_warnings(plan),
        footnote=("Dates include the winter model (cold-soil germination and short-day growth delay). Yields and "
                  "agronomic values are %s, not seed-packet data. Plantings with "
                  "bags_to_plant = 0 are recommendations only and are not counted above. Dollar values use the "
                  "Market Prices table (Atlanta terminal wholesale, USDA retail ads, regional farmers-market proxy); "
                  "crops with no price count as $0, so compare channels with the share-priced line in mind.")
                 % estimate_origin(zone),
    )


def example_site_warning(settings):
    """A garden made without a postal code, and without its own zone, latitude or frost dates, plans for the example
    site (#169): say so on the cover, with how to give your own. A data folder with no garden.toml (made by `garden data import-ods` alone) takes its frost dates from
    the workbook, so it gets no warning."""
    from .. import config
    if not settings or config.get(settings, "site.postal_code"):
        return []
    site_keys = ("site.zone", "site.latitude", "site.last_spring_frost", "site.first_fall_frost")
    if any(site_value(settings, key) != config.KEYS[key][1] for key in site_keys):
        return []                                    # the gardener gave their own zone, latitude or frost dates
    return ["WARNING: no postal code was given, so this plan uses the example site's zone, latitude and frost dates "
            "(Lawrence, KS, 66044: zone 6b, latitude 39.0, last spring frost Apr 17, first fall frost Oct 22). "
            "For your own: `garden config zone --postal YOUR-POSTAL-CODE` (US), or set site.zone, site.latitude and "
            "the frost dates with `garden config set`; then `garden report build` again. If you garden in 66044, "
            "giving that postal code removes this warning."]


def estimate_origin(zone):
    """How the yields and agronomic values were made: generalized estimates for zone 8b, which a garden in another
    zone should be told rather than see them relabelled as its own (rule 8)."""
    if zone.lower() == "8b":
        return "generalized zone 8b estimates"
    return "generalized estimates made for zone 8b (not yet checked for zone %s)" % zone


def at_a_glance(plan, enabled, bagged_enabled, anchors):
    total_pounds = sum(number_or_zero(row["est_total_yield_lb"]) for row in enabled)
    facts = [
        Fact("Varieties with plantings enabled", "%d" % len({row["variety"] for row in enabled})),
        Fact("Plantings enabled", "%d of %d in the plan (the rest are recommendations)"
             % (len(bagged_enabled), len(plan.bagged()))),
        Fact("Bag-plantings enabled (bags x plantings)", "%g" % sum(row["bags_to_plant"] for row in bagged_enabled)),
        Fact("Anticipated harvest, enabled plantings", "{:,.0f} lb".format(total_pounds)),
    ] + perennial_facts(plan.results.budget["summary"]) + [
        Fact("Planting actions span", date_span(row["action_date"] for row in enabled)),
        Fact("Last harvest window ends", long_date(max((row["harvest_window_end"] for row in enabled
                                                        if row["harvest_window_end"]), default=None))),
    ]

    values = [sum(number_or_zero(row["est_value_%s_usd" % channel]) for row in enabled) for channel, _ in PRICE_CHANNELS]
    facts.append(Fact("Projected harvest value: wholesale / retail / farmers market",
                      " / ".join("${:,.0f}".format(value) for value in values)))

    placeholder_value = sum(number_or_zero(row["est_value_farmers_market_usd"]) for row in enabled
                            if row["price_farmers_market_basis"] == "placeholder")
    ratios = plan.results.price_ratios
    facts.append(Fact("Farmers-market value that is PLACEHOLDER",
                      "${:,.0f} of the farmers-market total, extrapolated as {:.2f} x wholesale (mean of {} crops "
                      "with real data)".format(placeholder_value, ratios["average"] or 0, ratios["count"]),
                      estimate=True))

    shares = []
    for channel, _ in PRICE_CHANNELS:
        priced = sum(number_or_zero(row["est_total_yield_lb"]) for row in enabled
                     if number_or_zero(row["price_%s_per_lb" % channel]) > 0)
        shares.append("{:.0%}".format(priced / total_pounds) if total_pounds else "n/a")
    facts.append(Fact("Share of harvest (lb) with a market price", " / ".join(shares)))

    facts.extend(anchor_facts(anchors))
    return facts


def perennial_facts(summary):
    """Perennials' share of the projected harvest (#279 Q2), or nothing when the plan has none."""
    perennial_pounds = summary.get("projected_harvest_perennial_lb") or 0
    if not perennial_pounds:
        return []
    return [Fact("Projected harvest from perennials",
                 "{:,.0f} lb, {:.0%} of the projected harvest".format(perennial_pounds, summary["perennial_share"]),
                 estimate=True)]


def bags_and_harvest_chart(plan):
    """Bags in use and projected harvest by week, on one chart (#274), for the cover."""
    budget = plan.results.budget
    weeks = budget["weeks"]
    summary = budget["summary"]
    runs = gaps.hungry_gaps(plan.inputs, plan.results, need_lb_per_week=garden_need(plan))

    lag = summary.get("harvest_lag_weeks")
    lag_note = ""
    if lag is not None:
        lag_note = ("Estimate: harvest follows bags in use by about %d weeks (the enabled annuals' time from bag to "
                    "first harvest, weighted by their bags)." % lag)

    counted = [name for name in (summary.get("counted_as_annual_by_default") or "").split("; ") if name]
    counted_note = ""
    if counted:
        counted_note = ("Counted as annuals, until you say you keep them over winter: %s. To count one as a "
                        "perennial: garden crops set VARIETY annual_perennial \"tender perennial (kept over "
                        "winter)\"." % ", ".join(counted))

    return HarvestChart(
        title="Bags in use and projected harvest by week",
        weeks=[week["week_start"] for week in weeks],
        perennial_lb=[week["projected_harvest_perennial_lb"] for week in weeks],
        annual_lb=[week["projected_harvest_annual_lb"] for week in weeks],
        bags=[week["bags_in_use_total"] for week in weeks],
        hungry_runs=[(run.first_week, run.last_day, run.kind) for run in runs],
        lag_note=lag_note,
        counted_note=counted_note,
    )


def anchor_facts(anchors):
    """Plan start and frost dates, as the Settings anchors name them (NOW26, LSF27, FFF27, LSF28)."""
    names = sorted(anchors, key=lambda name: (anchors[name] or datetime.date.max))
    starts = [name for name in names if name.upper().startswith("NOW")]
    spring = [name for name in names if name.upper().startswith("LSF")]
    fall = [name for name in names if name.upper().startswith("FFF")]
    facts = []
    if starts and spring:
        facts.append(Fact("Plan start / last spring frost %d" % anchors[spring[0]].year,
                          "%s / %s" % (long_date(anchors[starts[0]]), long_date(anchors[spring[0]]))))
    if fall and len(spring) > 1:
        facts.append(Fact("First fall frost %d / last spring frost %d" % (anchors[fall[0]].year, anchors[spring[1]].year),
                          "%s / %s" % (long_date(anchors[fall[0]]), long_date(anchors[spring[1]]))))
    return facts


def cover_warnings(plan):
    warnings = []
    mismatched = sum(1 for row in plan.rows if str(row["pair_check"] or "").startswith("MISMATCH"))
    if mismatched:
        warnings.append("Heads-up: %d Plantings rows are flagged MISMATCH in pair_check: an indoor-start seed row and "
                        "its transplant row have different bag counts." % mismatched)

    late = lateness.summary(plan.late)
    if late:
        warnings.append("Heads-up: " + late)
    return warnings


# ----------------------------------------------------------------------------------------------- day length
def daylight_chart(plan, settings):
    """Day length for every day the Weekly table covers, at the garden's latitude (#169)."""
    latitude = float(site_value(settings, "site.latitude"))
    first_day, last_day = plan_span(plan)
    lengths = daylight.day_lengths(latitude, first_day, last_day)

    anchors = plan.inputs.settings.anchor_dates
    frosts = sorted(((frost_label(name), day) for name, day in anchors.items()
                     if day and frost_label(name) and first_day <= day <= last_day), key=lambda frost: frost[1])
    stalls = [(start, end) for start, end in plan.inputs.settings.winter_stalls if start <= last_day and end >= first_day]

    shortest = min(lengths, key=lambda day_and_hours: day_and_hours[1])
    longest = max(lengths, key=lambda day_and_hours: day_and_hours[1])
    note = ("Hours from sunrise to sunset at %s. Shortest: %s (%s); longest: %s (%s). The shaded band is the "
            "winter slow-down on Settings, when the model grows plants at a fraction of their normal pace."
            % (latitude_text(latitude), daylight.hours_and_minutes(shortest[1]), long_date(shortest[0]),
               daylight.hours_and_minutes(longest[1]), long_date(longest[0])))
    return DaylightChart("Day Length at Your Garden", latitude, [day for day, _ in lengths],
                         [hours for _, hours in lengths], frosts, stalls, note,
                         subtitle="for latitude: %.1f degrees %s." % (abs(latitude), "North" if latitude >= 0 else "South"),
                         short_days=short_days_text(latitude, first_day.year),
                         correction=("Wrong latitude? `garden config zone --postal YOUR-POSTAL-CODE` looks it up "
                                     "(US), or `garden config set site.latitude 34.1` sets it; then "
                                     "`garden report build` again."))


def short_days_text(latitude, year):
    """What the days under SHORT_DAY_HOURS mean here: when they fall, and why they matter to a grower. Day length
    repeats each year (to within a minute), so one whole winter stands for every winter: July to June in the north,
    January to December in the south (where winter is June and July)."""
    if latitude >= 0:
        one_winter = daylight.day_lengths(latitude, datetime.date(year, 7, 1), datetime.date(year + 1, 6, 30))
    else:
        one_winter = daylight.day_lengths(latitude, datetime.date(year, 1, 1), datetime.date(year, 12, 31))
    runs = short_day_runs(one_winter)
    if not runs:
        return ("Your days never drop below %d hours, so short days alone don't stop growth here; cold does."
                % daylight.SHORT_DAY_HOURS)
    first, last = runs[0]
    spans = "%s to %s each winter" % (month_day(first), month_day(last))
    return ("Days under %d hours (the dotted line): %s. With so little light most vegetables all but stop growing, "
            "whatever the temperature, and pick up again as the days lengthen (growers call it the Persephone "
            "period). Fall crops should be near full size before then: through these weeks a garden holds its "
            "harvest more than it grows it." % (daylight.SHORT_DAY_HOURS, spans))


def month_day(day):
    """Dec 10, Jan 4: no year, no leading zero."""
    return "%s %d" % (day.strftime("%b"), day.day)


def short_day_runs(lengths):
    """[(first day, last day)] of each unbroken run of days under SHORT_DAY_HOURS."""
    runs = []
    for day, hours in lengths:
        if hours >= daylight.SHORT_DAY_HOURS:
            continue
        if runs and (day - runs[-1][1]).days == 1:
            runs[-1] = (runs[-1][0], day)
        else:
            runs.append((day, day))
    return runs


def plan_span(plan):
    """The first and last day of the Weekly table: the span the plan's dates fall in."""
    week_starts = [week["week_start"] for week in plan.results.weekly]
    return min(week_starts), max(week_starts) + datetime.timedelta(days=6)


def frost_label(anchor_name):
    """"LSF27" -> "last spring frost", "FFF27" -> "first fall frost"; other anchors (NOW26) -> ""."""
    name = anchor_name.upper()
    if name.startswith("LSF"):
        return "last spring frost"
    if name.startswith("FFF"):
        return "first fall frost"
    return ""


def latitude_text(latitude):
    return "%.1f° %s" % (abs(latitude), "N" if latitude >= 0 else "S")


# ----------------------------------------------------------------------------------------------- budget
BAG_COLUMNS = [
    Column("bag_size_gal", "Bag size (gal)", "number"),
    Column("peak_bags_in_use", "Peak bags in use", "count"),
    Column("price_per_bag", "Price per bag", "usd"),
    Column("bag_cost", "Bag cost", "usd0"),
    Column("soil_cu_ft", "Soil (cu ft)", "cu_ft"),
    Column("soil_cost", "Soil cost", "usd0"),
    Column("total_cost", "Total cost", "usd0"),
]


def budget_section(plan):
    budget = plan.results.budget
    bag_totals = dict(budget["bag_totals"], bag_size_gal="Total")
    summary = budget["summary"]

    return BudgetSection(
        intro=("Peak bags = the most bags occupied at the same time (a bag is occupied from planting to "
               "harvest_window_end). Buy that many; reuse bags between plantings. Costs use the placeholder prices "
               "on Settings."),
        bag_table=Table(BAG_COLUMNS, budget["bag_sizes"], totals=bag_totals),
        summary=[
            Fact("Indoor-start pairs out of sync", "%d" % summary["indoor_start_pairs_out_of_sync"],
                 "Seed and starts rows must match; see pair_check on Plantings."),
            Fact("Annual soil top-up estimate", "${:,.2f}".format(summary["annual_soil_topup_cost"])),
            Fact("Weeks in plan with no food harvest", "%d" % summary["weeks_with_no_food_harvest"]),
            Fact("Weeks in plan", "%d" % summary["weeks_in_plan"]),
            Fact("Projected harvest, total (lb)", "{:,.1f}".format(summary["projected_harvest_lb"])),
        ] + perennial_budget_facts(summary) + [
            Fact("Yield harvested after the chart window (lb)", "{:,.1f}".format(summary["yield_after_weekly_view_lb"]),
                 "Plantings total yield minus the weekly total; late harvests (after %s) fall outside the weekly "
                 "view." % last_day_shown(budget["weeks"])),
        ],
        value_table=harvest_value_table(budget["value"]),
        value_note=("Value = pounds x USD/lb from the Market Prices table (wholesale: Atlanta terminal market; retail: "
                    "USDA retail ads; farmers market: regional proxy, or a PLACEHOLDER extrapolated from wholesale). "
                    "Crops with no price count as $0."),
        week_table=budget_week_table(plan, budget["weeks"]),
        charts=budget_charts(plan, budget["weeks"]),
        hungry_gaps=gaps.hungry_gaps(plan.inputs, plan.results, need_lb_per_week=garden_need(plan)),
    )


def perennial_budget_facts(summary):
    """Perennials' share in the Budget's checks (#279), in pounds and as a percentage; nothing without perennials."""
    perennial_pounds = summary.get("projected_harvest_perennial_lb") or 0
    if not perennial_pounds:
        return []
    return [Fact("of which from perennials (lb)",
                 "{:,.1f} ({:.0%})".format(perennial_pounds, summary["perennial_share"]),
                 "Perennials, and tender perennials you keep over winter; the rest are annuals.", estimate=True)]


def garden_need(plan):
    """The household's weekly need (growing.need_lb_per_week), or None: the lean line on the Budget page."""
    from ..plant_gaps import configured_need
    return configured_need(plan.data_folder) if getattr(plan, "data_folder", None) else None


def last_day_shown(weeks):
    return (weeks[-1]["week_start"] + datetime.timedelta(days=6)).isoformat() if weeks else "n/a"


VALUE_LINES = (                      # (key, label, format)
    ("value_of_enabled_plantings", "Value of enabled plantings", "usd"),
    ("placeholder_value", "of which farmers-market PLACEHOLDER value", "usd"),
    ("revenue_per_soil_gallon", "Revenue per gallon of soil (US$/gal)", "usd"),
    ("bag_and_soil_cost", "Bag + soil cost (table above)", "usd"),
    ("value_minus_cost", "Value minus bag + soil cost", "usd"),
    ("harvest_with_no_price_lb", "Harvest with no price (lb), counts as $0", "lb"),
    ("share_of_harvest_with_a_price", "Share of harvest (lb) that has a price", "percent"),
)


def harvest_value_table(value):
    """One row per figure, one column per kind of price: the Budget's projected-value block."""
    columns = [Column("item", "Projected harvest value (US$)")] + [Column(channel, label, "mixed")
                                                                  for channel, label in PRICE_CHANNELS]
    rows = []
    for key, label, number_format in VALUE_LINES:
        row = {"item": label, "_format": number_format}
        for channel, _ in PRICE_CHANNELS:
            row[channel] = value[channel].get(key)
        rows.append(row)
    row_classes = ["estimate" if key == "placeholder_value" else "" for key, _, _ in VALUE_LINES]
    return Table(columns, rows, row_classes=row_classes)


def budget_week_table(plan, weeks):
    sizes = [size.gallons for size in plan.inputs.settings.bag_sizes]
    columns = [Column("week_start", "Week of", "date")]
    columns += [Column("bags_in_use_%s_gal" % gallons_label(gallons), "%g gal" % gallons, "count") for gallons in sizes]
    columns += [
        Column("bags_in_use_total", "Bags in use", "count"),
        Column("food_crops_in_harvest", "Food crops in harvest", "count"),
        Column("harvest_check", "Check"),
        Column("projected_harvest_lb", "Harvest (lb)", "lb"),
        Column("projected_value_wholesale_usd", "Wholesale $", "usd"),
        Column("projected_value_retail_usd", "Retail $", "usd"),
        Column("projected_value_farmers_market_usd", "Farmers mkt $", "usd"),
    ]
    row_classes = ["warning" if week["harvest_check"] == "GAP" else "" for week in weeks]
    return Table(columns, weeks, row_classes=row_classes)


def budget_charts(plan, weeks):
    week_starts = [week["week_start"] for week in weeks]

    # bags in use and projected harvest are one chart, on the cover (#274)
    return [
        Chart("Food crops in harvest by week", week_starts,
              {"food crops in harvest": [week["food_crops_in_harvest"] for week in weeks]}, "plantings"),
    ]


def gallons_label(gallons):
    return ("%g" % gallons).replace(".", "_")


# ----------------------------------------------------------------------------------------------- shopping
def shopping_section(plan, data_folder):
    """What to buy (#72): the same ShoppingList `garden shop` prints, with the bags owned from garden.toml."""
    from .. import config, paths
    from ..model import shopping
    workspace_folder = paths._ws_of(data_folder)
    settings = {}
    if workspace_folder:
        try:
            settings = config.read(os.path.join(workspace_folder, paths.CONFIG_NAME))
        except (OSError, ValueError):
            settings = {}
    return shopping.shopping_list(plan.inputs, plan.results, config.bags_owned(settings))


# ----------------------------------------------------------------------------------------------- weekly
WEEKLY_COLUMNS = [
    Column("week_start", "Week of", "date"),
    Column("iso_week", "ISO week"),
    Column("start_indoors", "Start indoors", "count"),
    Column("transplant", "Transplant", "count"),
    Column("direct_sow", "Direct sow", "count"),
    Column("plant_propagules", "Plant slips, tubers, crowns", "count"),
    Column("total_actions", "Total actions", "count"),
    Column("seeds_or_plants_qty", "Seeds or plants", "count"),
]


def weekly_section(plan):
    results = plan.results
    totals = dict(results.weekly_totals, week_start="Total", iso_week="")
    busy_weeks = [week for week in results.weekly if week["total_actions"]]
    quiet = len(results.weekly) - len(busy_weeks)
    return WeeklySection(
        intro=("Counts of Plantings rows (with bags_to_plant above 0) whose action date falls in each Monday-to-Sunday "
               "week. An indoor-started planting counts twice: once when the seed is sown indoors and again when it is "
               "transplanted. The week's plantings are listed on Plantings by calendar_key (it starts with the ISO "
               "week). Weeks with nothing to plant are left out (%d of %d)." % (quiet, len(results.weekly))),
        week_table=Table(WEEKLY_COLUMNS, busy_weeks, totals=totals),
        summary=[
            Fact("Plantings rows with bags_to_plant > 0", "%d" % results.weekly_summary["enabled_plantings"]),
            Fact("Check: rows outside weeks shown", "%d" % results.weekly_summary["actions_outside_weeks_shown"]),
        ],
        note=("Units: counts are Plantings rows (one planting action each). Seeds or plants is the quantity to sow or "
              "set out, including the seed overage factor from Settings."),
    )


# ----------------------------------------------------------------------------------------------- plantings
PLANTING_COLUMNS = [
    Column("state", "Status"),
    Column("species_variety", "Planting"),
    Column("row_type", "Step"),
    Column("action_date", "Action date", "date"),
    Column("first_harvest_date", "First harvest", "date"),
    Column("harvest_window_end", "Window ends", "date"),
    Column("bags_to_plant", "Bags", "count"),
    Column("est_total_yield_lb", "Est. lb", "lb"),
    Column("annual_perennial", "Life cycle"),
    Column("bag_size_min_pref_gal", "Bag gal (min / pref)"),
    Column("pair_check", "Pair check"),
]


def plantings_section(plan):
    late_by_row = {(late.planting_id, late.row_type): late for late in plan.late}
    rows = []
    row_classes = []
    for row in in_date_order(plan.rows):
        late = late_by_row.get((row["planting_id"], row["row_type"])) if row["enabled"] else None
        rows.append(dict(row, state=late.label().upper() if late else planting_state(row)))
        mismatched = str(row["pair_check"] or "").startswith("MISMATCH")
        row_classes.append(planting_row_class(row, mismatched, late))

    pairs_out_of_sync = plan.results.budget["summary"]["indoor_start_pairs_out_of_sync"]
    notes = []
    if pairs_out_of_sync:
        notes.append("ATTENTION: %d indoor-start pair(s) out of sync. Seed row and starts row need the same "
                     "bags_to_plant; see the rows marked in Pair check." % pairs_out_of_sync)
    if plan.late:
        notes.append("LATE: %s %s" % (lateness.summary(plan.late), lateness.CAVEAT))
    attention = " ".join(notes)
    return PlantingsSection(
        intro=("Every planting step in the plan, in the order the work comes (by action date, earliest first): "
               "enabled ones (bags above 0) and the ones the plan recommends that are currently disabled. What "
               "feeds you in fall is planted in spring and summer."),
        attention=attention,
        table=Table(PLANTING_COLUMNS, rows, row_classes=row_classes),
    )


def planting_row_class(row, mismatched, late):
    """A row's style: a pair mismatch first, then late (#289: the warning colour) or very late (red), then
    enabled or disabled. The Status column says "LATE 12 DAYS" too, so the page reads in black and white."""
    if mismatched:
        return "warning"
    if late is not None:
        return "very-late" if late.is_red else "late"
    return "enabled" if row["enabled"] else "disabled"


def in_date_order(rows):
    """Plantings by action date, earliest first (@hesco, #277, 2026-12-16); a row with no date keeps its plan order,
    after the dated ones. sorted() is stable, so rows on the same day keep their plan order too."""
    dated = sorted((row for row in rows if row.get("action_date")), key=lambda row: row["action_date"])
    undated = [row for row in rows if not row.get("action_date")]
    return dated + undated


def planting_state(row):
    if not row["enabled"]:
        return "disabled"
    return STATUS_LABELS.get(str(row.get("status") or "").strip().lower(), "ENABLED")


# ----------------------------------------------------------------------------------------------- settings
SETTINGS_TITLE_PREFIX = "Settings"
IDENTIFIER = re.compile(r"^[a-z][a-z0-9_]*$")


def settings_blocks(connection, results):
    """The Settings table as headed groups. A row with a label and nothing else starts a group; a row of column
    names (date, value, price_per_bag_usd ...) heads its table. Nominal soil per bag size comes from the model."""
    blocks = []
    current = None
    header = None
    for label, value, meaning in connection.execute("SELECT a, b, c FROM settings ORDER BY line"):
        if label is None:
            continue
        if value is None and meaning is None:
            if str(label).startswith(SETTINGS_TITLE_PREFIX):
                continue
            current = TextBlock(str(label), [], Table([], []))
            blocks.append(current)
            header = None
            continue
        if current is None:
            current = TextBlock("", [], Table([], []))
            blocks.append(current)
        if is_header_row(label, value, meaning):
            header = [str(label), str(value), str(meaning or "")]
            if current.table.rows:                 # a second table inside a group: give it its own block
                current = TextBlock("", [], Table([], []))
                blocks.append(current)
            current.table.columns = [Column("label", header[0]), Column("value", header[1], "setting"),
                                     Column("meaning", header[2])]
            continue
        if header is None and not current.table.columns:
            current.table.columns = [Column("label", "setting"), Column("value", "value", "setting"),
                                     Column("meaning", "meaning")]
        current.table.rows.append({"label": label, "value": value, "meaning": meaning or ""})

    for block in blocks:
        if block.table.columns and block.table.columns[0].label == "bag_size_gal":
            for row in block.table.rows:
                row["meaning"] = "{:.2f} cu ft of soil (nominal)".format(
                    results.soil_cu_ft_by_bag_size.get(row["label"], 0))
            block.table.columns[2] = Column("meaning", "nominal_soil_cu_ft")
    return [block for block in blocks if block.table.rows]


def is_header_row(label, value, meaning):
    return (isinstance(label, str) and isinstance(value, str) and IDENTIFIER.match(label) is not None
            and IDENTIFIER.match(value) is not None and (meaning is None or isinstance(meaning, str)))


# ----------------------------------------------------------------------------------------------- Read me, Columns
def plan_text_replacements(connection, data_folder):
    """{sheet: {template text: this plan's text}} for the cells that name the plan year, place and dates (#32, #73):
    the same table `garden sheet build` fills in, so a 2028 garden's report says 2028 throughout."""
    from .. import plantexts
    replacements = {}
    for sheet_name, _cell, template_text, filled_text in plantexts.filled_texts(connection, data_folder):
        replacements.setdefault(sheet_name, {})[template_text] = filled_text
    return replacements


def workbook_texts(template_workbook, replacements=None):
    """{"Read me": [TextBlock], "Columns": [TextBlock]}: the workbook's own documentation, read from the template
    (no LibreOffice), with this plan's texts in place of the template's (`replacements`). Upper-case lines are
    headings."""
    from .. import odsread
    if not os.path.exists(template_workbook):
        return {}
    replacements = replacements or {}
    sheets = odsread.read_ods(template_workbook, sheets=["Read me", "Columns"])
    return {"Read me": read_me_blocks(sheet_lines(sheets.get("Read me", []), replacements.get("Read me"))),
            "Columns": column_guide_blocks(sheet_lines(sheets.get("Columns", []), replacements.get("Columns")))}


def sheet_lines(rows, replacements=None):
    """Non-empty rows as lists of cell texts. A cell whose text is exactly a template text in `replacements` reads as
    the plan's text instead; a cell someone rewrote is left as it is."""
    replacements = replacements or {}
    lines = []
    for row in rows:
        cells = [str(value).strip() if value is not None else "" for value, _ in row]
        cells = [replacements.get(cell, cell) for cell in cells]
        while cells and not cells[-1]:
            cells.pop()
        if any(cells):
            lines.append(cells)
    return lines


def is_heading(text):
    letters = [character for character in text if character.isalpha()]
    return bool(letters) and text == text.upper() and len(text) < 90


def read_me_blocks(lines):
    blocks = [TextBlock("", [])]
    for cells in lines:
        text = " ".join(cell for cell in cells if cell)
        if is_heading(text):
            blocks.append(TextBlock(text, []))
        else:
            blocks[-1].paragraphs.append(text)
    return [block for block in blocks if block.heading or block.paragraphs]


COLUMN_GUIDE_HEADER = "column"


def column_guide_blocks(lines):
    """The Columns sheet: a title, an introduction, then tables of (column, kind, meaning, units, notes), with
    upper-case headings between them."""
    blocks = [TextBlock("", [])]
    columns = None
    for cells in lines:
        if cells[0] == COLUMN_GUIDE_HEADER and len(cells) >= 3:
            columns = [Column("c%d" % index, label) for index, label in enumerate(cells)]
            continue
        if columns and len(cells) >= 2 and not is_heading(cells[0]):
            block = blocks[-1]
            if block.table is None:
                block.table = Table(columns, [])
            block.table.rows.append({"c%d" % index: cell for index, cell in enumerate(cells)})
            continue
        if is_heading(cells[0]):
            blocks.append(TextBlock(cells[0], [cell for cell in cells[1:] if cell]))
        else:
            blocks[-1].paragraphs.append(" ".join(cell for cell in cells if cell))
    return [block for block in blocks if block.heading or block.paragraphs or block.table]


# ----------------------------------------------------------------------------------------------- variety pages
def variety_pages(plan, photo_folder, vendor_photos):
    """One page per variety with at least one planting enabled, in alphabetical order."""
    enabled_varieties = sorted({row["variety"] for row in plan.enabled()})
    sources = plan.market_sources()
    credits = photo_credits(photo_folder)
    pages = []
    for variety in enabled_varieties:
        rows = sorted((row for row in plan.rows if row["variety"] == variety),
                      key=lambda row: (row["action_date"] or datetime.date.max, row["row_type"]))
        pages.append(variety_page(variety, rows, sources.get(variety, {}),
                                  variety_photo_list(variety, photo_folder, credits, vendor_photos),
                                  plan.results.price_ratios))
    return pages


def variety_page(variety, rows, price_sources, photos, price_ratio):
    enabled = [row for row in rows if row["enabled"]]
    bagged = [row for row in rows if row["row_type"] != START_INDOORS]
    bagged_enabled = [row for row in bagged if row["enabled"]]
    disabled = [row for row in bagged if not row["enabled"]]
    first = rows[0]

    chart, chart_totals = harvest_chart(variety, bagged)
    enabled_pounds = sum(number_or_zero(row["est_total_yield_lb"]) for row in bagged_enabled)
    summary = ("%d bagged planting(s) enabled (%g bag-plantings, est. %.1f lb); %d more recommended planting(s) "
               "currently disabled (up to est. %.1f lb if all were enabled, at one bag each)."
               % (len(bagged_enabled), sum(row["bags_to_plant"] for row in bagged_enabled), enabled_pounds,
                  len(disabled), chart_totals["all_lb"]))

    value_table, has_placeholder, per_gallon, value_enabled = variety_value(rows, enabled, disabled, price_sources, price_ratio)
    stem = shared_note_sentences(rows)
    return VarietyPage(
        variety=variety,
        summary=summary,
        boxes=variety_fact_boxes(first, rows),
        photos=photos,
        harvest_chart=chart,
        harvest_totals=chart_totals,
        value_table=value_table,
        value_has_placeholder=has_placeholder,
        value_per_soil_gallon=per_gallon,
        growing_notes=" ".join(stem),
        plantings=variety_planting_table(rows, stem),
        bags_enabled=sum(row["bags_to_plant"] for row in bagged_enabled),
        value_enabled=value_enabled,
    )


def variety_fact_boxes(first, rows):
    bagged = [row for row in rows if row["row_type"] != START_INDOORS] or rows
    indoor_leads = [row["indoor_lead_days"] for row in rows if number_or_zero(row["indoor_lead_days"]) > 0]
    how = first["start_method"] or ""
    if indoor_leads:
        how += " (indoor lead %s days)" % value_range(indoor_leads)
    sun = "%s h/day; fit on 6 h pad: %s" % (plain(first["sun_hours_needed"]), plain(first["sun_fit_6hr"]))
    if first["needs_push_into_sun"] == "yes":
        sun += "; needs pushing into the sun"
    per_plant = number_or_zero(first["est_yield_lb_per_plant"])
    per_bag = per_plant * number_or_zero(first["plants_per_bag"])
    slowdown = ", ".join(sorted({str(row["winter_slowdown_applies"]) for row in rows
                                 if row["winter_slowdown_applies"] is not None}))
    return [
        ("Type and handling", [
            ("Life cycle", plain(first["annual_perennial"])),
            ("Harvest style", plain(first["harvest_type"])),
            ("Food crop", plain(first["food_crop"])),
            ("How it goes in the bag", how),
        ]),
        ("Planting conditions", [
            ("Planting depth", "%s in" % plain(first["planting_depth_in"])),
            ("Spacing / thin to", "%s in / %s in" % (plain(first["spacing_in"]), plain(first["thin_to_in"]))),
            ("Bag size (min / preferred)", "%s / %s gal" % (plain(first["bag_size_min_gal"]),
                                                             plain(first["bag_size_preferred_gal"]))),
            ("Plants per bag", plain(first["plants_per_bag"])),
            ("Root depth", "%s in" % plain(first["root_depth_in"])),
            ("Sun", sun),
        ]),
        ("Timing and yield", [
            ("Days to germinate (warm soil)", plain(first["days_to_germinate"])),
            ("Days to first harvest (normal season)", value_range(row["days_to_harvest"] for row in bagged)),
            ("Harvest window", "%s days" % value_range(row["harvest_window_days"] for row in bagged)),
            ("Yield per plant / per bag", "%s lb / %.1f lb" % (plain(per_plant), per_bag)),
            ("Data confidence", plain(first["date_confidence"])),
        ]),
        ("Climate tolerance", [
            ("Cold hardy to", "%s F" % plain(first["cold_hardy_to_F"])),
            ("Bolt risk above", temperature_or_na(first["bolt_risk_temp_F"])),
            ("Growth stalls above", temperature_or_na(first["heat_tolerance_F"])),
            ("Winter slowdown applied", slowdown),
        ]),
    ]


def variety_value(rows, enabled, disabled, price_sources, price_ratio):
    """The value block: per kind of price, US$/lb, the value of the enabled plantings, and the value if every
    recommended planting were enabled at one bag each."""
    first = rows[0]
    is_placeholder = first["price_farmers_market_basis"] == "placeholder"
    soil_gallons = sum(number_or_zero(row["soil_gal"]) for row in enabled)
    table_rows = []
    row_classes = []
    value_enabled = {}
    for channel, label in PRICE_CHANNELS:
        price = number_or_zero(first["price_%s_per_lb" % channel])
        worth_enabled = sum(number_or_zero(row["est_value_%s_usd" % channel]) for row in enabled)
        worth_all = worth_enabled + sum(one_bag_pounds(row) * price for row in disabled)
        value_enabled[channel] = worth_enabled
        placeholder = channel == "farmers_market" and is_placeholder and price > 0
        source = price_sources.get(channel, "")
        if placeholder:
            source = ("PLACEHOLDER (not market data): %.2f x wholesale $%.2f/lb; ratio = mean of %d crops with real "
                      "data for both" % (price_ratio["average"] or 0,
                                         round_half_away_from_zero(number_or_zero(first["price_wholesale_per_lb"]), 2),
                                         price_ratio["count"]))
        table_rows.append({"channel": label + (" (placeholder)" if placeholder else ""),
                           "price": price if price > 0 else None,
                           "value_enabled": worth_enabled if price > 0 else None,
                           "value_all": worth_all if price > 0 else None,
                           "source": source if price > 0 else "no price found for this crop"})
        row_classes.append("estimate" if placeholder else "")

    columns = [Column("channel", "Channel"), Column("price", "USD / lb", "usd"),
               Column("value_enabled", "Enabled plantings", "usd"),
               Column("value_all", "If all recommended plantings enabled", "usd"), Column("source", "Price source")]
    per_gallon = None
    if soil_gallons > 0:
        per_gallon = {channel: value_enabled[channel] / soil_gallons for channel, _ in PRICE_CHANNELS}
        per_gallon["soil_gal"] = soil_gallons
    has_placeholder = any(row_classes)
    return Table(columns, table_rows, row_classes=row_classes), has_placeholder, per_gallon, value_enabled


def one_bag_pounds(row):
    return number_or_zero(row["plants_per_bag"]) * number_or_zero(row["est_yield_lb_per_plant"])


def variety_planting_table(rows, stem):
    columns = [Column("state", "Status"), Column("step", "Step"), Column("action_date", "Action date", "date"),
               Column("in_bag_date", "In bag", "date"), Column("est_emergence_date", "Emerges", "date"),
               Column("first_harvest_date", "First harvest", "date"),
               Column("harvest_window_end", "Window ends", "date"), Column("bags_to_plant", "Bags", "count"),
               Column("qty_to_plant", "Qty", "count"), Column("winter_days", "Winter +days", "count"),
               Column("pounds", "Est. lb", "lb"), Column("note", "Notes")]
    table_rows = []
    for row in rows:
        winter_days = number_or_zero(row["cold_germ_extra_days"]) + number_or_zero(row["winter_growth_delay_days"])
        table_rows.append(dict(
            row,
            state=planting_state(row).lower() if not row["enabled"] else planting_state(row),
            step=STEP_NAMES.get(row["row_type"], row["row_type"]),
            winter_days=winter_days or None,
            pounds=None if row["row_type"] == START_INDOORS else row["est_total_yield_lb"],
            note=planting_note(row, stem),
        ))
    row_classes = ["enabled" if row["enabled"] else "disabled" for row in rows]
    return Table(columns, table_rows, row_classes=row_classes)


def sentences(text):
    if not isinstance(text, str):
        return []
    return [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", text) if sentence.strip()]


def shared_note_sentences(rows):
    """The sentences every planting of the variety shares: the variety's growing notes."""
    note_sets = [set(sentences(row["notes"])) for row in rows]
    return [sentence for sentence in sentences(rows[0]["notes"]) if all(sentence in notes for notes in note_sets)]


def planting_note(row, stem):
    """What is particular to this planting, once the shared growing notes are taken out."""
    rest = [sentence for sentence in sentences(row["notes"]) if sentence not in stem]
    rest = [sentence for sentence in rest if not sentence.startswith(("Indoor seed start", "(Merged"))]
    rest = [sentence.replace("Planting ", "#").replace(" of ", "/") if sentence.startswith("Planting ") else sentence
            for sentence in rest]
    note = " ".join(rest)
    if row["row_type"] == START_INDOORS:
        note = (note + " Tray, not a bag; pairs with the transplant row.").strip()
    return note


def harvest_chart(variety, bagged_rows):
    """Pounds per week: each planting's yield spread evenly over its harvest window (the Weekly method). Enabled
    plantings at their bags; recommended-but-disabled ones at one bag each."""
    harvesting = [row for row in bagged_rows if row["first_harvest_date"] and row["harvest_window_end"]]
    if not harvesting:
        return Chart("Anticipated harvest: " + variety, [], {}, "lb per week"), {"enabled_lb": 0.0, "all_lb": 0.0}

    first_week = monday_of(min(row["first_harvest_date"] for row in harvesting) - datetime.timedelta(days=14))
    last_day = max(row["harvest_window_end"] for row in harvesting) + datetime.timedelta(days=14)
    weeks = []
    week = first_week
    while week <= last_day:
        weeks.append(week)
        week += datetime.timedelta(days=7)

    enabled = [0.0] * len(weeks)
    disabled = [0.0] * len(weeks)
    for row in harvesting:
        pounds = number_or_zero(row["est_total_yield_lb"]) if row["enabled"] else one_bag_pounds(row)
        window_days = (row["harvest_window_end"] - row["first_harvest_date"]).days + 1
        target = enabled if row["enabled"] else disabled
        for index, week_start in enumerate(weeks):
            overlap_start = max(row["first_harvest_date"], week_start)
            overlap_end = min(row["harvest_window_end"], week_start + datetime.timedelta(days=6))
            overlap_days = (overlap_end - overlap_start).days + 1
            if overlap_days > 0:
                target[index] += pounds / window_days * overlap_days

    series = {"enabled plantings": enabled}
    if any(disabled):
        series["recommended but disabled (1 bag each)"] = disabled
    totals = {"enabled_lb": round(sum(enabled), 1), "all_lb": round(sum(enabled) + sum(disabled), 1)}
    return Chart("Anticipated harvest: " + variety, weeks, series, "lb per week"), totals


def monday_of(day):
    return day - datetime.timedelta(days=day.weekday())


# ----------------------------------------------------------------------------------------------- photos
def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60]


def photo_credits(photo_folder):
    import json
    path = os.path.join(photo_folder, "credits.json") if photo_folder else None
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as credits_file:
        return json.load(credits_file)


def variety_photo_list(variety, photo_folder, credits, vendor_photos):
    """The vendor's photo of the variety as sold (#27) first, then the plant photos picked with `garden images add`."""
    photos = []
    vendor_photo = (vendor_photos.get(variety) or [None])[0]
    if vendor_photo:
        photos.append({"file": vendor_photo["file"], "caption": "As sold (%s)" % vendor_photo["vendor"],
                       "credit": "As sold: %s" % vendor_photo["credit"]})
    if not photo_folder:
        return photos
    for kind, caption in PHOTO_KINDS:
        path = plant_photo(photo_folder, slug(variety), kind)
        if not path:
            continue
        credit = credits.get("%s/%s" % (slug(variety), kind)) or {}
        credit_text = "%s: %s (%s)" % (caption, str(credit.get("author", ""))[:40], credit.get("license", "")) if credit else ""
        photos.append({"file": path, "caption": caption, "credit": credit_text})
    return photos


def plant_photo(photo_folder, variety_slug, kind):
    for extension in (".jpg", ".jpeg", ".png"):
        path = os.path.join(photo_folder, variety_slug, kind + extension)
        if os.path.exists(path):
            return path
    return None


# ----------------------------------------------------------------------------------------------- small formatting
def plain(value):
    """A number without needless decimals (6.0 -> 6), anything else as text, nothing as ''."""
    if value is None:
        return ""
    if isinstance(value, float):
        return "%g" % value
    return str(value)


def temperature_or_na(value):
    if value is None or str(value).strip().lower() in ("", "n/a"):
        return "n/a"
    return "%s F" % plain(value)


def value_range(values):
    numbers = [value for value in values if isinstance(value, (int, float))]
    if not numbers:
        return ""
    low, high = min(numbers), max(numbers)
    return plain(low) if low == high else "%s to %s" % (plain(low), plain(high))


def long_date(day):
    return day.strftime("%b %d, %Y") if day else "n/a"


def date_span(days):
    days = [day for day in days if day]
    if not days:
        return "n/a"
    return "%s to %s" % (long_date(min(days)), long_date(max(days)))
