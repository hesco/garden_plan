"""`garden prices list [--missing CHANNEL]`: US$ per pound per crop and kind of market, with where each came from.

A farmers-market price marked * is a PLACEHOLDER: the average farmers-market/wholesale ratio x the wholesale price
(an estimate, rule 8). --missing CHANNEL lists the crops with no researched price for that channel (wholesale, retail,
farmers-market): the research to-do list."""
from . import db, prices
from .cli import OK, NOTHING

TARGET, NAME, HELP = "prices", "list", "US$ per pound per crop and market, with sources"


def add_arguments(parser):
    parser.add_argument("--missing", metavar="CHANNEL", help="only crops with no researched price for this channel")
    parser.add_argument("--sources", action="store_true", help="show each price's source")


def per_pound(value):
    return "%.2f" % value if value is not None else "-"


def run(a, out):
    missing = prices.channel_of(a.missing) if a.missing else None
    connection = db.connect(db.data_dir(a.data_dir), readonly=True)
    try:
        rows = prices.price_table(connection, missing=missing)
    finally:
        connection.close()
    if not rows:
        out.info("No crops match.")
        return NOTHING

    out.info("%-44s %10s %10s %14s" % ("variety (US$ per lb)", "wholesale", "retail", "farmers mkt"))
    for row in rows:
        farmers_market = per_pound(row["farmers_market_usd_per_lb"]) + ("*" if row["estimate"] else " ")
        out.info("%-44s %10s %10s %14s" % (row["variety"][:44], per_pound(row["wholesale_usd_per_lb"]),
                                           per_pound(row["retail_usd_per_lb"]), farmers_market))
        if a.sources:
            for channel in prices.CHANNELS:
                if row["%s_source" % channel]:
                    out.info("    %s: %s" % (prices.CHANNEL_NAMES[channel], row["%s_source" % channel]))
            if row["estimate"]:
                out.info("    farmers market: " + row["farmers_market_basis"])
    out.info("%d crop(s). * = farmers-market PLACEHOLDER (estimated from wholesale)." % len(rows))
    return OK
