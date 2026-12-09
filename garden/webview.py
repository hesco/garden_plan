"""Pages for `garden serve` (#25 spike): the garden shown in a browser, built only on the API endpoints.

Every page is a function that takes the data folder and returns HTML, so the pages can be tested without a server and
a real GUI could reuse the same calls: `doctor.diagnose`, `plant_list.list_plantings`, `shop.shopping_for_garden`.
Read-only: nothing here changes the garden.
"""
import html

from . import db, doctor, plant_list, shop

STYLE = """
body { font: 15px/1.45 system-ui, sans-serif; margin: 2rem auto; max-width: 64rem; padding: 0 1rem; color: #1d2a1d; }
nav a { margin-right: 1rem; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0 1.5rem; }
th, td { text-align: left; padding: .25rem .5rem; border-bottom: 1px solid #dde3dd; }
td.number, th.number { text-align: right; font-variant-numeric: tabular-nums; }
.ok { color: #2e7d32; } .warn { color: #b26a00; } .fail { color: #c62828; }
.note { color: #5b665b; }
"""

PAGES = {}      # path -> (title, function(data_folder) -> body HTML)


def page(path, title):
    def register(function):
        PAGES[path] = (title, function)
        return function
    return register


def render(path, data_folder):
    """(status, HTML) for a path: 200 with the page, or 404."""
    if path not in PAGES:
        return 404, document("Not found", "<p>No page %s.</p>" % escape(path))
    title, body = PAGES[path]
    return 200, document(title, body(data_folder))


def document(title, body):
    links = "".join('<a href="%s">%s</a>' % (path, escape(page_title)) for path, (page_title, _) in PAGES.items())
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>%s · garden</title><style>%s</style></head>"
            "<body><nav>%s</nav><h1>%s</h1>%s<p class='note'>Read-only view (#25 spike). Change the plan with the "
            "<code>garden</code> command, then reload.</p></body></html>" % (escape(title), STYLE, links,
                                                                             escape(title), body))


def escape(value):
    return html.escape("" if value is None else str(value))


def table(headings, rows, number_columns=()):
    head = "".join("<th%s>%s</th>" % (" class='number'" if index in number_columns else "", escape(heading))
                   for index, heading in enumerate(headings))
    body = ""
    for row in rows:
        cells = "".join("<td%s>%s</td>" % (" class='number'" if index in number_columns else "", escape(value))
                        for index, value in enumerate(row))
        body += "<tr>%s</tr>" % cells
    return "<table><tr>%s</tr>%s</table>" % (head, body)


@page("/", "Plan")
def plan_page(data_folder):
    """What is enabled, with its dates: `garden plant list --enabled --dates`."""
    connection = db.connect(data_folder)
    try:
        plantings = plant_list.list_plantings(connection, enabled=True, dates=True)
    finally:
        connection.close()

    if not plantings:
        return "<p>Nothing enabled yet: <code>garden plant enable VARIETY</code>.</p>"
    rows = [(planting["species_variety"], planting["row_type"], planting["bags_to_plant"], planting["action_date"],
             planting["in_bag_date"], planting["first_harvest_date"], planting["harvest_window_end"],
             planting["status"]) for planting in plantings]
    return ("<p>%d enabled planting step(s).</p>" % len(plantings)
            + table(["Variety", "Step", "Bags", "Action", "In bag", "First harvest", "Harvest ends", "Status"],
                    rows, number_columns=(2,)))


@page("/shop", "Shopping list")
def shopping_page(data_folder):
    """`garden shop`: bags by best size, soil, seed, plants."""
    shopping = shop.shopping_for_garden(data_folder)
    bags = table(["Size (gal)", "Needed", "Owned", "To buy", "Cost"],
                 [("%g" % line.gallons, line.needed, line.owned, line.to_buy, shop.money(line.cost))
                  for line in shopping.bags], number_columns=(0, 1, 2, 3, 4))
    seeds = table(["Variety", "Seeds", "First sown", "Cost"],
                  [(line.variety, line.seeds_needed, line.first_sowing, shop.money(line.cost))
                   for line in shopping.seeds], number_columns=(1, 3))
    plants = table(["Variety", "Quantity", "As", "Needed by"],
                   [(line.variety, line.quantity, line.kind, line.needed_by) for line in shopping.plants],
                   number_columns=(1,))
    return ("<h2>Bags</h2>" + bags
            + "<p>Soil for new bags: %.1f cu ft (%s).</p>" % (shopping.soil_new_cu_ft, shop.money(shopping.soil_new_cost))
            + "<h2>Seed</h2>" + seeds + "<h2>Plants to buy</h2>" + plants
            + "<p><b>%s</b> for everything with a price.</p>" % shop.money(shopping.total_priced))


@page("/doctor", "Health")
def doctor_page(data_folder):
    """`garden doctor --quick`: the installation and the data, as findings."""
    findings = doctor.diagnose(data_folder, quick=True)
    items = "".join("<li class='%s'>%s%s</li>" % (finding.level, escape(finding.text),
                                                  " → <code>%s</code>" % escape(finding.how_to_fix)
                                                  if finding.how_to_fix else "")
                    for finding in findings)
    return "<ul>%s</ul>" % items
