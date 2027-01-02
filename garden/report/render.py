"""The report as HTML, printed to one PDF with Playwright's Chromium (#56, phase 3).

Each section is printed on its own so its page count is known; then the cover and contents are printed with the
page numbers, everything is merged, and a running footer ("2027 Grow-Bag Garden Plan · Budget ... Page 3 of 58")
and bookmarks are added. Needs pypdf, matplotlib and Playwright with Chromium; no LibreOffice.
"""
import dataclasses
import datetime
import html
import io
import os
import sys

from . import charts
from ..model import gaps
from .content import PRICE_CHANNELS

STYLESHEET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.css")
FLOWING_MARGINS = {"top": "0.5in", "bottom": "0.65in", "left": "0.55in", "right": "0.55in"}
NO_MARGINS = {"top": "0", "bottom": "0", "left": "0", "right": "0"}
FIT_TO_PAGE_SCRIPT = """
document.querySelectorAll('.page.fit').forEach(page => {
  const inner = page.querySelector('.inner');
  const available = page.clientHeight - 1.0 * 96;
  const height = inner.scrollHeight;
  if (height > available) {
    const scale = available / height;
    inner.style.transform = 'scale(' + scale + ')';
    inner.style.width = (100 / scale) + '%';
  }
});
"""


@dataclasses.dataclass
class PrintedSection:
    title: str                  # contents and bookmark title
    footer: str                 # running footer label
    description: str
    pdf: bytes
    pages: int
    first_page: int = 0
    in_contents: bool = True
    children: list = None       # [(bookmark title, page offset in this section)]


# ----------------------------------------------------------------------------------------------- formatting
def format_value(value, number_format, row=None):
    """A table cell's text, from its raw value and the column's format."""
    if number_format == "mixed" and row is not None:
        number_format = row.get("_format", "text")
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    if number_format in ("count", "number", "setting"):
        return "%g" % value if isinstance(value, float) else str(value)
    if number_format == "lb":
        return "{:,.1f}".format(value)
    if number_format == "usd":
        return ("-${:,.2f}" if value < 0 else "${:,.2f}").format(abs(value))
    if number_format == "usd0":
        return ("-${:,.0f}" if value < 0 else "${:,.0f}").format(abs(value))
    if number_format == "percent":
        return "{:.0%}".format(value)
    if number_format == "cu_ft":
        return "{:,.1f}".format(value)
    if number_format == "date" and isinstance(value, datetime.date):
        return value.isoformat()
    return str(value)


NUMERIC_FORMATS = {"count", "number", "lb", "usd", "usd0", "percent", "cu_ft", "mixed"}
escape = html.escape


def table_html(table, css_class="data", wrap_columns=()):
    """A content.Table as an HTML table; the header repeats on every printed page."""
    def cell_class(column):
        classes = []
        if column.format in NUMERIC_FORMATS:
            classes.append("num")
        if column.format == "date":
            classes.append("date")
        if column.key in wrap_columns:
            classes.append("wrap")
        return " class='%s'" % " ".join(classes) if classes else ""

    head = "".join("<th%s>%s</th>" % (cell_class(column), escape(column.label)) for column in table.columns)
    body = []
    for index, row in enumerate(table.rows):
        row_class = table.row_classes[index] if table.row_classes else ""
        cells = "".join("<td%s>%s</td>" % (cell_class(column), escape(format_value(row.get(column.key), column.format, row)))
                        for column in table.columns)
        body.append("<tr class='%s'>%s</tr>" % (row_class, cells))
    if table.totals:
        cells = "".join("<td%s>%s</td>" % (cell_class(column), escape(format_value(table.totals.get(column.key), column.format)))
                        for column in table.columns)
        body.append("<tr class='total'>%s</tr>" % cells)
    return "<table class='%s'><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (css_class, head, "".join(body))


def facts_html(facts):
    rows = []
    for fact in facts:
        value_class = " class='estimate'" if fact.estimate else ""
        note = "<td class='fact-note'>%s</td>" % escape(fact.note) if fact.note else "<td></td>"
        rows.append("<tr><th>%s</th><td%s>%s</td>%s</tr>" % (escape(fact.label), value_class, escape(fact.value), note))
    return "<table class='facts'>%s</table>" % "".join(rows)


def section_head(kicker, title):
    return "<div class='section-head'><div class='kicker'>%s</div><h2>%s</h2></div>" % (escape(kicker), escape(title))


# ----------------------------------------------------------------------------------------------- sections
def cover_html(report):
    cover = report.cover
    warnings = "".join("<div class='warning'>%s</div>" % escape(warning) for warning in cover.warnings)
    title_lines = escape(cover.title).replace(" Garden", "<br>Garden", 1)
    return ("<section class='page cover'><div class='band'></div>"
            "<div class='kicker'>%s</div><h1>%s</h1><div class='subtitle'>%s</div>"
            "<div class='generated'><b>Report generated</b> %s<br><b>From</b> %s</div>"
            "<h3>At a glance</h3>%s%s%s%s<div class='footnote'>%s</div></section>"
            % (escape(cover.kicker), title_lines, escape(cover.subtitle),
               escape(cover.generated.strftime("%A, %B %d, %Y at %H:%M %Z")), escape(cover.source),
               facts_html(cover.facts), estimate_key_html(cover.facts), cover_chart_html(cover.harvest_chart), warnings,
               escape(cover.footnote)))


def estimate_key_html(facts):
    """What orange italic means (rule 8), said where it's first seen (@hesco, 2026-12-18: "is that supposed to
    communicate something?"), in the regular text color; nothing when no fact is an estimate."""
    if not any(fact.estimate for fact in facts):
        return ""
    return ("<div class='estimate-key'>Values in orange italic are estimates, worked out from generalized figures "
            "rather than researched for your garden. The report marks every estimate this way.</div>")


def cover_chart_html(chart):
    """Bags in use and projected harvest (#274) on the cover, with the lag and how tender perennials were counted."""
    if chart is None:
        return ""
    notes = "".join("<div class='chart-note estimate'>%s</div>" % escape(note)
                    for note in (chart.lag_note, chart.counted_note) if note)
    return "<div class='chart cover-chart'>%s</div>%s" % (charts.harvest_chart_svg(chart), notes)


def contents_html(sections, variety_entries):
    rows = "".join("<tr><td class='title'>%s<div class='description'>%s</div></td><td class='page-number'>%d</td></tr>"
                   % (escape(section.title), escape(section.description), section.first_page)
                   for section in sections if section.in_contents)
    per_column = (len(variety_entries) + 2) // 3 or 1
    columns = []
    for start in range(0, len(variety_entries), per_column):
        items = "".join("<li><span>%s</span><b>%d</b></li>" % (escape(name), page)
                        for name, page in variety_entries[start:start + per_column])
        columns.append("<ul>%s</ul>" % items)
    return ("<section class='page contents'><h1>Contents</h1><table class='toc'>%s</table>"
            "<h3 style='margin-top:20px'>Varieties (Appendix A)</h3><div class='variety-columns'>%s</div></section>"
            % (rows, "".join(columns)))


def budget_html(report):
    budget = report.budget
    chart_html = "".join("<div class='chart'>%s</div>" % charts.chart_svg(chart, height_in=2.3)
                         for chart in budget.charts)
    return (section_head(report.title, "Budget")
            + "<p class='intro'>%s</p>" % escape(budget.intro)
            + "<h3>Bags and soil to buy</h3>" + table_html(budget.bag_table, "data compact")
            + "<h3>Plan checks</h3>" + facts_html(budget.summary)
            + "<h3>Projected harvest value</h3>" + table_html(budget.value_table, "data compact")
            + "<p class='note'>%s</p>" % escape(budget.value_note)
            + "<h3>Charts</h3>" + chart_html
            + hungry_gaps_html(budget.hungry_gaps, budget.hunger_threshold)
            + "<h3 style='page-break-before: always'>Weekly view (weeks start Monday)</h3>"
            + table_html(budget.week_table))


REPORT_CANDIDATES = 5


def hunger_threshold_html(threshold):
    """The hunger threshold, as the window's Harvest by Week page says it (#354), and how to set it."""
    if not threshold:
        return ""
    from ..model import gaps
    how = ("Set it with <code>garden config set growing.need_lb_per_week N</code>, or Set Hunger Threshold on the "
           "window's Harvest by Week page.")
    estimate = " class='estimate'" if threshold["source"] == "formula" else ""
    return "<p%s>%s %s</p>" % (estimate, escape(gaps.hunger_threshold_sentence(threshold), quote=False), how)


def hungry_gaps_html(runs, threshold=None):
    """#119: the weeks with no enabled food crop in harvest, and the disabled plantings that would fill them
    (`garden plant gaps`). Pounds are estimates at one bag, shown as such (rule 8)."""
    if not runs:
        return ("<h3>Hungry gaps</h3>%s<p class='note'>None: an enabled food crop is in harvest every week.</p>"
                % hunger_threshold_html(threshold))
    intro = ("Weeks with no enabled food crop in harvest (the Budget's GAP weeks) and lean weeks (under the hunger "
             "threshold above), and the disabled plantings in your plan that would harvest in them; the best "
             "%d per run. Pounds are <span class='estimate'>estimates</span> for one bag. Enable one with "
             "<code>garden plant bags PLANTING_ID N</code>; <code>garden plant gaps</code> lists the commands."
             % REPORT_CANDIDATES)
    parts = ["<h3>Hungry gaps and lean weeks</h3>%s<p class='note'>%s</p>" % (hunger_threshold_html(threshold), intro)]
    for run in runs:
        kind = "lean: %.1f lb short in all" % run.pounds_short if run.kind == "lean" else "nothing to eat"
        parts.append("<p><b>%s to %s</b> (%d week%s, %s)</p>" % (run.first_week, run.last_day, run.weeks,
                                                                "" if run.weeks == 1 else "s", kind))
        if run.candidates:
            rows = "".join(
                "<tr><td>%s</td><td>%s #%s</td><td>%s</td><td>%s to %s</td><td class='number'>%d</td>"
                "<td class='number estimate'>%.1f</td><td class='number estimate'>%.2f</td></tr>"
                % (escape(candidate.variety), escape(candidate.row_type), candidate.planting_number,
                   "%s (next year)" % candidate.action_date if candidate.too_late else candidate.action_date,
                   candidate.first_harvest_date, candidate.harvest_window_end, candidate.gap_weeks_covered,
                   candidate.pounds_per_bag_in_gap, candidate.pounds_per_bag_per_week)
                for candidate in run.candidates[:REPORT_CANDIDATES])
            parts.append("<table class='data compact'><tr><th>Disabled planting</th><th>Step</th>"
                         "<th>Sow or plant by</th><th>Harvest</th><th>Weeks of the run in harvest</th>"
                         "<th>lb per bag in the gap</th><th>lb per bag per week</th></tr>%s</table>" % rows)
        if run.uncovered_weeks:
            parts.append("<p class='note'>Nothing in your plan harvests in %d of these weeks (%s): new varieties or "
                         "templates are needed for them.</p>"
                         % (len(run.uncovered_weeks), escape(gaps.week_ranges(run.uncovered_weeks))))
    return "".join(parts)


def shopping_html(report):
    """What to buy (#72): bags by best size (owned vs to buy), soil, seed packets, plants to buy, totals."""
    from .content import Column, Table
    shop = report.shopping
    bags = Table([Column("size", "Bag size"), Column("needed", "Needed (most at once)", "count"),
                  Column("owned", "Owned", "count"), Column("to_buy", "To buy", "count"),
                  Column("each", "Each", "usd"), Column("cost", "Cost", "usd"), Column("first", "First needed", "date")],
                 [{"size": "%g gal" % line.gallons, "needed": line.needed, "owned": line.owned, "to_buy": line.to_buy,
                   "each": line.price_each, "cost": line.cost, "first": line.first_needed} for line in shop.bags])
    seeds = Table([Column("variety", "Variety"), Column("seeds", "Seeds to sow", "count"),
                   Column("first", "First sown", "date"), Column("buy", "Packets"), Column("cost", "Cost", "usd")],
                  [{"variety": line.variety, "seeds": line.seeds_needed, "first": line.first_sowing,
                    "buy": packet_text(line), "cost": line.cost} for line in shop.seeds],
                  row_classes=["estimate" if line.estimate_from else "" for line in shop.seeds])
    plants = Table([Column("variety", "Variety"), Column("quantity", "Quantity", "count"), Column("kind", "As"),
                    Column("needed_by", "Needed by", "date")],
                   [{"variety": line.variety, "quantity": line.quantity, "kind": line.kind,
                     "needed_by": line.needed_by} for line in shop.plants])
    owned_note = ("" if shop.owned_counted else
                  "<p class='note'>Bags you own are not counted yet: <code>garden config set growing.bags_owned "
                  "\"5:12, 7:4\"</code>.</p>")
    soil = Table([Column("purpose", "Soil"), Column("cu_ft", "Cubic feet"), Column("each", "Per cu ft", "usd"),
                  Column("cost", "Cost", "usd"), Column("first", "First needed", "date")],
                 [{"purpose": line.purpose, "cu_ft": "%.1f" % line.cubic_feet, "each": line.price_per_cu_ft,
                   "cost": line.cost, "first": line.first_needed} for line in shop.soil])
    unpriced_bags = sum(1 for line in shop.bags if line.to_buy and line.cost is None)
    unpriced_seed = sum(1 for line in shop.seeds if line.cost is None)
    estimated_seed = [line for line in shop.seeds if line.estimate_from]
    parts = []
    if unpriced_bags:
        parts.append("%d bag size(s) with no price on Settings" % unpriced_bags)
    if unpriced_seed:
        parts.append("seed for %d variet%s with no packet recorded (`garden seed fetch` a vendor page)"
                     % (unpriced_seed, "y" if unpriced_seed == 1 else "ies"))
    if shop.plants:
        parts.append("the %d plant purchase(s) above (buy locally; no price recorded)" % len(shop.plants))
    missing = "<p class='note'>Not in the total: %s.</p>" % escape("; ".join(parts)) if parts else ""
    return (section_head(report.title, "Shopping list")
            + "<p class='intro'>What the enabled plantings need for their best harvest. Each planting is planned in "
              "the bag size it grows best in, never a smaller one to fit what you own; the bags you own are taken "
              "off. Prices come from Settings and the seed costs you recorded. A variety still to be decided borrows the "
              "price of a named variety of its crop, shown as an estimate (orange italic); anything else without a "
              "price is listed.</p>"
            + "<h3>Bags</h3>" + table_html(bags, "data compact") + owned_note
            + "<h3>Soil</h3>" + table_html(soil, "data compact")
            + "<h3>Seed</h3>" + table_html(seeds, "data wrap", wrap_columns=("buy",))
            + ("<h3>Plants to buy</h3>" + table_html(plants, "data compact") if shop.plants else "")
            + "<h3>Total</h3><p>Bags %s, soil %s, seed %s: <b>%s</b> for everything with a researched price.</p>"
            % (format_value(shop.budget["bags"], "usd"), format_value(shop.budget["soil"], "usd"),
               format_value(shop.budget["seed"], "usd"), format_value(shop.total_priced, "usd"))
            + ("<p class='estimate'>Plus an estimated %s for %d seed line(s) of varieties still to be decided, priced "
               "from a named variety of the same crop (orange italic above). Research a packet for each "
               "(<code>garden seed add URL</code>) and its real price replaces the estimate.</p>"
               % (format_value(shop.total_estimated, "usd"), len(estimated_seed)) if estimated_seed else "")
            + missing)


def packet_text(line):
    if not line.packets:
        return line.note
    count, packet = line.packets[0]
    text = "%d x %s from %s (%s)" % (count, packet.get("packet_label") or "%s seeds" % packet["seed_count"],
                                    packet.get("vendor"), packet.get("observed_date"))
    return "estimate, as %s: %s" % (line.estimate_from, text) if line.estimate_from else text


def settings_html(report):
    parts = [section_head(report.title, "Settings")]
    parts.append(daylight_html(report.daylight))
    for block in report.settings:
        if block.heading:
            parts.append("<h3>%s</h3>" % escape(block.heading))
        parts.append(table_html(block.table, "data compact wrap"))
    return "".join(parts)


def daylight_html(chart):
    """Day length at the garden's latitude (#169), first on the Settings page: the season the settings describe."""
    if chart is None or not chart.days:
        return ""
    return ("<h3 class='chart-title'>%s</h3><div class='chart-subtitle'>%s</div><div class='chart'>%s</div>"
            "<p class='note'>%s</p><p class='note'>%s</p><p class='note'>%s</p>"
            % (escape(chart.title), escape(chart.subtitle), charts.daylight_svg(chart), escape(chart.short_days),
               escape(chart.note), escape(chart.correction)))


def text_blocks_html(report, kicker, title, blocks):
    parts = [section_head(kicker, title)]
    for block in blocks:
        if block.heading:
            parts.append("<h3>%s</h3>" % escape(block.heading))
        parts.extend("<p>%s</p>" % escape(paragraph) for paragraph in block.paragraphs)
        if block.table is not None and block.table.rows:
            parts.append(table_html(block.table, "data wrap"))
    return "".join(parts)


def plantings_html(report):
    section = report.plantings
    attention = "<div class='attention'>%s</div>" % escape(section.attention) if section.attention else ""
    return (section_head("Appendix D", "Plantings: every planting step") + "<p class='intro'>%s</p>" % escape(section.intro)
            + attention + table_html(section.table))


def weekly_html(report):
    section = report.weekly
    return (section_head("Appendix E", "Weekly: what goes in the ground each week")
            + "<p class='intro'>%s</p>" % escape(section.intro) + table_html(section.week_table)
            + "<h3>Checks</h3>" + facts_html(section.summary) + "<p class='note'>%s</p>" % escape(section.note))


def appendix_index_html(report, first_variety_page):
    rows = []
    for index, page in enumerate(report.varieties):
        placeholder = page.value_has_placeholder and page.value_enabled["farmers_market"] > 0
        per_gallon = page.value_per_soil_gallon["farmers_market"] if page.value_per_soil_gallon else None
        rows.append({
            "variety": page.variety,
            "bags": page.bags_enabled,
            "wholesale": page.value_enabled["wholesale"] or None,
            "retail": page.value_enabled["retail"] or None,
            "farmers_market": page.value_enabled["farmers_market"] or None,
            "per_gallon": per_gallon,
            "page": first_variety_page + index,
            "_estimate": placeholder,
        })
    from .content import Column, Table
    table = Table([Column("variety", "Variety"), Column("bags", "Bags enabled", "count"),
                   Column("wholesale", "Wholesale $", "usd0"), Column("retail", "Retail $", "usd0"),
                   Column("farmers_market", "Farmers mkt $", "usd0"),
                   Column("per_gallon", "Farmers mkt $ per gal soil", "usd"), Column("page", "Report page", "count")],
                  rows, row_classes=["estimate" if row["_estimate"] else "" for row in rows])
    return ("<section class='page appendix-index'><div class='inner'>"
            + section_head("Appendix A", "Variety summaries")
            + "<p class='intro'>One page for each variety with at least one planting enabled (bags_to_plant above 0). "
              "Each page gives the variety's growing data, then every planting of it in the plan: enabled ones, and "
              "ones the plan recommends that are currently disabled.</p>"
            + table_html(table)
            + "<p class='note'><span class='estimate'>Orange italic</span> = relies on a PLACEHOLDER farmers-market "
              "price extrapolated from wholesale (average farmers-market/wholesale ratio). Revenue per gallon = "
              "projected value of enabled plantings / soil gallons in their bags.</p></div></section>")


def variety_html(page, number, count, report_page, built):
    boxes = "".join("<div class='box'><h3>%s</h3><table>%s</table></div>"
                    % (escape(title), "".join("<tr><th>%s</th><td>%s</td></tr>" % (escape(label), escape(value))
                                              for label, value in items))
                    for title, items in page.boxes)
    photos = ""
    if page.photos:
        figures = "".join("<figure><img src='file://%s'><figcaption>%s</figcaption></figure>"
                          % (escape(photo["file"]), escape(photo["caption"])) for photo in page.photos)
        credits = "; ".join(photo["credit"] for photo in page.photos if photo["credit"])
        photos = "<div class='photos'>%s</div>%s" % (figures, "<div class='credits'>Photos: %s</div>" % escape(credits)
                                                     if credits else "")
    totals = "enabled: %.1f lb" % page.harvest_totals["enabled_lb"]
    if page.harvest_totals["all_lb"] > page.harvest_totals["enabled_lb"]:
        totals += "  |  if all enabled: %.1f lb" % page.harvest_totals["all_lb"]
    chart = "<div class='chart'>%s</div>" % charts.chart_svg(page.harvest_chart, height_in=2.2, totals_text=totals)

    per_gallon = ""
    if page.value_per_soil_gallon:
        figures = page.value_per_soil_gallon
        per_gallon = ("<p class='note'>Per gallon of soil in the enabled bags (%g gal): farmers market $%.2f%s; "
                      "wholesale $%.2f; retail $%.2f.</p>"
                      % (figures["soil_gal"], figures["farmers_market"],
                         " (PLACEHOLDER-based)" if page.value_has_placeholder else "",
                         figures["wholesale"], figures["retail"]))
    notes = escape(page.growing_notes) if page.growing_notes else "None recorded."
    return ("<section class='page variety fit'><div class='inner'>"
            "<div class='head'><div><div class='kicker'>Appendix A &middot; variety %d of %d</div><h1>%s</h1></div>"
            "<div class='report-page'>Report page %d</div></div>"
            "<p class='summary'>%s</p><div class='boxes'>%s</div>%s%s"
            "<h3>Anticipated value of the harvest (US$, from Market Prices)</h3>%s%s"
            "<div class='growing-notes'><b>Growing notes:</b> %s</div>"
            "<h3>All plantings of this variety in the plan (enabled and recommended-but-disabled)</h3>%s"
            "<div class='footer-note'>From the plan database, built %s. Dates include the winter slowdown (cold "
            "germination + short-day growth delay). Generalized zone 8b estimates, not packet data.</div>"
            "</div></section>"
            % (number, count, escape(page.variety), report_page, escape(page.summary), boxes, photos, chart,
               table_html(page.value_table, "data value", wrap_columns=("source",)), per_gallon, notes,
               table_html(page.plantings, wrap_columns=("note",)), built))


def html_document(body, script=""):
    with open(STYLESHEET, encoding="utf-8") as stylesheet:
        style = stylesheet.read()
    return ("<!doctype html><html><head><meta charset='utf-8'><style>%s</style></head><body>%s%s</body></html>"
            % (style, body, "<script>%s</script>" % script if script else ""))


# ----------------------------------------------------------------------------------------------- printing
def chromium_search_folder(environment=None, platform=None):
    """(folder, why): where Playwright looks for its Chromium. PLAYWRIGHT_BROWSERS_PATH when set, else its default
    under the user's home, which moves with HOME: a throwaway HOME hides a Chromium that is installed."""
    environment = os.environ if environment is None else environment
    platform = platform or sys.platform
    if environment.get("PLAYWRIGHT_BROWSERS_PATH"):
        return environment["PLAYWRIGHT_BROWSERS_PATH"], "PLAYWRIGHT_BROWSERS_PATH"
    home = environment.get("HOME") or os.path.expanduser("~")
    if platform.startswith("win"):
        local = environment.get("LOCALAPPDATA") or os.path.join(home, "AppData", "Local")
        return os.path.join(local, "ms-playwright"), "Playwright's default, under %LOCALAPPDATA%"
    if platform == "darwin":
        return os.path.join(home, "Library", "Caches", "ms-playwright"), "Playwright's default, under HOME=%s" % home
    return os.path.join(home, ".cache", "ms-playwright"), "Playwright's default, under HOME=%s" % home


def chromium_missing_message(environment=None, platform=None):
    """The report's message when Chromium can't be launched: where it looked, and both ways out."""
    folder, why = chromium_search_folder(environment, platform)
    return ("the report needs Playwright's Chromium, and found none in %s (%s). Install it there: python3 -m "
            "playwright install chromium; or, if it is installed elsewhere (another HOME, say), point to it: "
            "export PLAYWRIGHT_BROWSERS_PATH=/path/to/ms-playwright" % (folder, why))


class Printer:
    """One Chromium for the whole report: prints HTML to PDF bytes. Playwright's Chromium when it is there; otherwise
    a Chromium the computer has (Debian's chromium, Google Chrome, Microsoft Edge on every Windows), run headless
    (@hesco, in chat, 2026-12-21 14:35: "can we get those dependencies managed in the installation, please?")."""

    def __init__(self, work_folder):
        self.work_folder = work_folder
        self.playwright = None
        self.browser = None
        self.system_browser = None

    def __enter__(self):
        playwright_problem = self.start_playwright()
        if playwright_problem is None:
            return self

        self.system_browser = system_chromium()
        if self.system_browser:
            return self

        from ..db import GardenError
        raise GardenError(playwright_problem + ". Or install a Chromium the report can use: on Debian, sudo apt "
                          "install chromium; on Windows, Microsoft Edge")

    def start_playwright(self):
        """None when Playwright's Chromium is running; otherwise why not, in words."""
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError:
            return "the report needs Playwright: pip install playwright && playwright install chromium"

        self.playwright = sync_playwright().start()
        try:
            self.browser = self.playwright.chromium.launch()
        except PlaywrightError:
            # Playwright is there, its Chromium is not (or not where it looks)
            self.playwright.stop()
            self.playwright = None
            return chromium_missing_message()
        return None

    def __exit__(self, *exception):
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()

    def print_html(self, name, document, margins):
        """PDF bytes of an HTML document (written to the work folder so file:// images load)."""
        path = os.path.join(self.work_folder, name + ".html")

        if self.system_browser:
            return print_with_system_chromium(self.system_browser, path, document, margins)

        with open(path, "w", encoding="utf-8") as html_file:
            html_file.write(document)
        page = self.browser.new_page()
        try:
            page.goto("file://" + path)
            page.wait_for_load_state("load")
            return page.pdf(width="8.5in", height="11in", print_background=True, margin=margins)
        finally:
            page.close()


def system_chromium(environment=None, platform=None):
    """The path of a Chromium-family browser on this computer that can print headless, or None.
    GARDEN_CHROMIUM names one by hand."""
    import shutil

    environment = os.environ if environment is None else environment
    platform = platform or sys.platform
    named = environment.get("GARDEN_CHROMIUM")
    if named:
        return named if os.path.isfile(named) else shutil.which(named)

    for command in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge",
                    "msedge"):
        found = shutil.which(command)
        if found:
            return found

    for path in known_browser_paths(environment, platform):
        if os.path.isfile(path):
            return path
    return None


def known_browser_paths(environment, platform):
    """Where Edge and Chrome install themselves when they aren't on the PATH (Windows, macOS)."""
    if platform.startswith("win"):
        program_folders = [environment.get(name) for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        return [os.path.join(folder, *parts) for folder in program_folders if folder
                for parts in (("Microsoft", "Edge", "Application", "msedge.exe"),
                              ("Google", "Chrome", "Application", "chrome.exe"))]
    if platform == "darwin":
        return ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    return []


def print_with_system_chromium(browser, path, document, margins):
    """PDF bytes from a headless Chromium on the command line. The page size and margins Playwright would pass go in
    the document as an @page rule, and backgrounds print as Playwright's print_background does."""
    import subprocess
    import tempfile

    page_rule = ("<style>@page { size: 8.5in 11in; margin: %s %s %s %s; } "
                 "html, body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }</style>"
                 % tuple(margins.get(side, "0") for side in ("top", "right", "bottom", "left")))
    with open(path, "w", encoding="utf-8") as html_file:
        html_file.write(document.replace("</head>", page_rule + "</head>", 1))

    pdf_path = path[:-len(".html")] + ".pdf"
    profile = tempfile.mkdtemp(prefix="garden-chromium-")
    # the browser prints and nothing else: no updates, sync or first-run calls home (the privacy policy's promise)
    quiet = ["--no-first-run", "--no-default-browser-check", "--disable-background-networking",
             "--disable-component-update", "--disable-sync", "--disable-extensions"]
    command = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer", "--print-to-pdf-no-header",
               "--user-data-dir=" + profile] + quiet + ["--print-to-pdf=" + pdf_path, file_url(path)]
    try:
        finished = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180,
                                  check=False)
        printed = wait_for_file(pdf_path, PDF_HANDOFF_SECONDS)
    finally:
        import shutil
        shutil.rmtree(profile, ignore_errors=True)

    if not printed:
        from ..db import GardenError

        browser_said = finished.stdout.decode("utf-8", errors="replace").strip()
        sys.stderr.write("garden: %s printing %s exited %s and said:\n%s\n"
                         % (browser, path, finished.returncode, browser_said or "(nothing)"))
        last_line = browser_said.splitlines()[-1] if browser_said else "it said nothing"
        raise GardenError("%s didn't print %s to a PDF (exit %s: %s)"
                          % (browser, os.path.basename(path), finished.returncode, last_line[:200]))
    with open(pdf_path, "rb") as pdf_file:
        return pdf_file.read()


PDF_HANDOFF_SECONDS = 15


def wait_for_file(path, seconds):
    """True once path exists, waiting up to `seconds`: on Windows, msedge.exe can hand the work to another of its
    processes and exit before the PDF is written."""
    import time

    deadline = time.monotonic() + seconds
    while not os.path.isfile(path):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.25)
    return True


def file_url(path):
    """A file:// URL for a local path, on Linux, macOS and Windows alike."""
    import pathlib
    return pathlib.Path(os.path.abspath(path)).as_uri()


def page_count(pdf_bytes):
    from pypdf import PdfReader
    return len(PdfReader(io.BytesIO(pdf_bytes)).pages)


def print_report(report, output_path, work_folder, built=None):
    """Print the whole report to output_path. Returns the PrintedSections (with their first pages)."""
    built = built or datetime.date.today().isoformat()
    os.makedirs(work_folder, exist_ok=True)
    with Printer(work_folder) as printer:
        def flowing(name, title, footer, description, body):
            pdf = printer.print_html(name, html_document(body), FLOWING_MARGINS)
            return PrintedSection(title, footer, description, pdf, page_count(pdf))

        front_pages = 2
        budget = flowing("budget", "Budget and charts", "Budget",
                         "Bags and soil to buy, harvest value, the weekly charts and the week-by-week view",
                         budget_html(report))
        shopping = flowing("shopping", "Shopping list", "Shopping list",
                           "Bags by size (owned and to buy), soil, seed packets and plants to buy", shopping_html(report))
        settings = flowing("settings", "Settings", "Settings", "Frost and anchor dates, grow-bag and soil prices, the "
                           "winter model", settings_html(report))

        appendix_first_page = front_pages + budget.pages + shopping.pages + settings.pages + 1
        appendix = print_variety_appendix(printer, report, appendix_first_page, built)

        read_me = flowing("read_me", "Appendix B: Read me", "Appendix B · Read me",
                          "How the workbook works, assumptions and change notes",
                          text_blocks_html(report, "Appendix B", "Read me", report.read_me))
        columns = flowing("columns", "Appendix C: Column guide", "Appendix C · Columns",
                          "Every column on Plantings and Varieties",
                          text_blocks_html(report, "Appendix C", "Column guide: Plantings and Varieties",
                                           report.columns))
        plantings = flowing("plantings", "Appendix D: Plantings", "Appendix D · Plantings",
                            "Every planting step, enabled and recommended-but-disabled", plantings_html(report))
        weekly = flowing("weekly", "Appendix E: Weekly summary", "Appendix E · Weekly",
                         "What goes in the ground each week", weekly_html(report))

        body_sections = [budget, shopping, settings, appendix, read_me, columns, plantings, weekly]
        next_page = front_pages + 1
        for section in body_sections:
            section.first_page = next_page
            next_page += section.pages

        variety_entries = [(page.variety, appendix.first_page + 1 + index) for index, page in enumerate(report.varieties)]
        front_pdf = printer.print_html("front", html_document(cover_html(report) + contents_html(body_sections,
                                                                                                 variety_entries)),
                                       NO_MARGINS)
        front = PrintedSection("Cover", "Contents", "", front_pdf, page_count(front_pdf), first_page=1, in_contents=False)

        sections = [front] + body_sections
        merged = merge(sections, report.title)
        stamped = stamp_footers(printer, merged, sections, report.title)
    with open(output_path, "wb") as output:
        output.write(stamped)
    return sections


def print_variety_appendix(printer, report, first_page, built):
    """Appendix A: an index page, then one page per variety (each scaled to fit its page)."""
    count = len(report.varieties)
    pages = [appendix_index_html(report, first_page + 1)]
    for index, variety in enumerate(report.varieties):
        pages.append(variety_html(variety, index + 1, count, first_page + 1 + index, built))
    pdf = printer.print_html("appendix", html_document("".join(pages), FIT_TO_PAGE_SCRIPT), NO_MARGINS)
    children = [(variety.variety, index + 1) for index, variety in enumerate(report.varieties)]
    return PrintedSection("Appendix A: Variety summaries", "Appendix A · Varieties",
                          "One page per variety with an enabled planting (%d varieties): photos, anticipated harvest "
                          "and its plantings" % count, pdf, page_count(pdf), children=children)


def merge(sections, title):
    """The sections in order, with bookmarks; PDF bytes."""
    from pypdf import PdfReader, PdfWriter
    writer = PdfWriter()
    for section in sections:
        for page in PdfReader(io.BytesIO(section.pdf)).pages:
            writer.add_page(page)

    writer.add_outline_item("Cover", 0)
    writer.add_outline_item("Contents", 1)
    for section in sections[1:]:
        parent = writer.add_outline_item(section.title, section.first_page - 1)
        for child_title, offset in section.children or []:
            writer.add_outline_item(child_title, section.first_page - 1 + offset, parent=parent)
    writer.add_metadata({"/Title": title + " report", "/Creator": "garden report build"})
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def stamp_footers(printer, pdf_bytes, sections, title):
    """Add "TITLE · SECTION" at the bottom left and "Page N of M" at the bottom right of every page but the cover."""
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(io.BytesIO(pdf_bytes))
    total = len(reader.pages)
    labels = [""] * total
    for section in sections:
        for offset in range(section.pages):
            labels[section.first_page - 1 + offset] = section.footer if section.first_page > 1 or offset else ""

    overlay_pages = []
    for number in range(1, total + 1):
        footer = "" if number == 1 else ("<span class='left'>%s &middot; %s</span><span class='right'>Page %d of %d</span>"
                                         % (escape(title), escape(labels[number - 1]), number, total))
        overlay_pages.append("<div class='sheet'>%s</div>" % footer)
    overlay_html = ("<!doctype html><meta charset='utf-8'><style>"
                    "body{margin:0}.sheet{width:8.5in;height:11in;position:relative;page-break-after:always}"
                    ".left,.right{position:absolute;bottom:0.25in;font:7.5pt 'Liberation Sans',Helvetica,Arial,sans-serif;"
                    "color:#5b6a60}.left{left:0.55in}.right{right:0.55in}</style><body>%s" % "".join(overlay_pages))
    overlay = PdfReader(io.BytesIO(printer.print_html("footers", overlay_html, NO_MARGINS)))

    writer = PdfWriter(clone_from=reader)
    for page, overlay_page in zip(writer.pages, overlay.pages):
        page.merge_page(overlay_page)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
