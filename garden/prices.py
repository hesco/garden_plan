"""Market prices as functions (#14): what each crop sells for, per kind of market, and where the price came from.

The market_prices table holds, per variety and channel (wholesale, retail, farmers market), a price for a unit of so
many pounds and its source; garden.model turns them into US$ per pound and fills a missing farmers-market price with
a PLACEHOLDER (the average farmers-market/wholesale ratio x wholesale; rule 8: an estimate, shown as one). Setting a
price records provenance "user" with your source, the same trail as an edit pulled from the workbook.

No printing, no prompts (#25): the `garden prices ...` modules only parse and print.
"""
import datetime

from . import model
from .crops import resolve_variety
from .db import GardenError
from .model import inputs as plan_inputs

CHANNELS = ("wholesale", "retail", "farmers_market")
CHANNEL_NAMES = {"wholesale": "wholesale", "retail": "retail", "farmers_market": "farmers market"}


def channel_of(text):
    """'farmers-market', 'fm', 'Farmers market' -> 'farmers_market'; GardenError for anything else."""
    key = str(text).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {"fm": "farmers_market", "farmers": "farmers_market", "market": "farmers_market"}
    key = aliases.get(key, key)
    if key not in CHANNELS:
        raise GardenError("channel must be one of: wholesale, retail, farmers-market")
    return key


def price_table(connection, missing=None):
    """[{"variety", "<channel>_usd_per_lb", "<channel>_source", "farmers_market_basis", "estimate"}] per variety,
    from the model. missing=CHANNEL keeps the varieties with no researched price for it: the research to-do list."""
    inputs = plan_inputs.read_inputs(connection)
    results = model.calculate_from_inputs(inputs)
    sources = {row["variety"]: row for row in inputs.market_prices}
    rows = []
    for calculated in results.market_prices:
        recorded = sources.get(calculated["variety"], {})
        row = {"variety": calculated["variety"],
               "farmers_market_basis": calculated["farmers_market_basis"],
               "estimate": str(calculated["farmers_market_basis"] or "").startswith("PLACEHOLDER")}
        for channel in CHANNELS:
            usd_per_lb = calculated["%s_usd_per_lb" % channel]
            if channel == "farmers_market":
                usd_per_lb = calculated["farmers_market_effective_usd_per_lb"]
            row["%s_usd_per_lb" % channel] = usd_per_lb
            row["%s_source" % channel] = recorded.get("%s_source" % channel)
        if missing is not None and has_researched_price(recorded, missing):
            continue
        rows.append(row)
    return rows


def has_researched_price(recorded, channel):
    return recorded.get("%s_price_usd" % channel) not in (None, "") and bool(recorded.get("%s_unit_lb" % channel))


def set_price(connection, name, channel, price_usd, unit_lb=1.0, source=None, today=None):
    """Record a price: price_usd for unit_lb pounds at a channel, with its source (provenance "user").
    price_usd "" clears the price. Returns {"variety", "channel", "old", "new", "unit_lb", "source"}.
    The caller commits."""
    variety = resolve_variety(connection, name, allow_prefix=False)
    channel = channel_of(channel)
    exists = connection.execute("SELECT 1 FROM market_prices WHERE variety = ?", (variety,)).fetchone()
    if not exists:
        next_ord = (connection.execute("SELECT MAX(ord) FROM market_prices").fetchone()[0] or 0) + 10
        connection.execute("INSERT INTO market_prices (ord, variety) VALUES (?, ?)", (next_ord, variety))

    columns = {"price": "%s_price_usd" % channel, "unit": "%s_unit_lb" % channel, "source": "%s_source" % channel}
    old = connection.execute('SELECT "%s", "%s" FROM market_prices WHERE variety = ?'
                             % (columns["price"], columns["unit"]), (variety,)).fetchone()
    clearing = price_usd in (None, "")
    new_price = None if clearing else positive_number(price_usd, "price")
    new_unit = None if clearing else positive_number(unit_lb, "unit (pounds)")
    today = (today or datetime.date.today()).isoformat()
    source = None if clearing else (source or "set with `garden prices set` %s (add the source)" % today)

    connection.execute('UPDATE market_prices SET "%s" = ?, "%s" = ?, "%s" = ? WHERE variety = ?'
                       % (columns["price"], columns["unit"], columns["source"]),
                       (new_price, new_unit, source, variety))
    for column in (columns["price"], columns["unit"]):
        if clearing:
            connection.execute("DELETE FROM provenance WHERE table_name = 'market_prices' AND key = ? "
                               "AND \"column\" = ?", (variety, column))
        else:
            connection.execute("INSERT OR REPLACE INTO provenance VALUES ('market_prices', ?, ?, 'user', ?)",
                               (variety, column, source))
    return {"variety": variety, "channel": channel, "old": tuple(old) if old else (None, None),
            "new": (new_price, new_unit), "source": source}


def positive_number(text, what):
    try:
        number = float(str(text).replace("$", "").replace(",", ""))
    except ValueError:
        raise GardenError("%s must be a number, not %r" % (what, text))
    if number <= 0:
        raise GardenError("%s must be above 0" % what)
    return int(number) if number.is_integer() else number
