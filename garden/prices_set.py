"""`garden prices set VARIETY CHANNEL PRICE [--per-lb N] [--source TEXT]`: record what a crop sells for.

CHANNEL is wholesale, retail or farmers-market. PRICE is in US$ for --per-lb pounds (default 1): a 3 lb bag at $20 is
`--per-lb 3 20`. The price's provenance becomes "user" with --source (a market report, an ad, your stall's sign) or a
note to add one. PRICE "" clears it; a cleared farmers-market price falls back to the PLACEHOLDER estimate."""
from . import db, prices
from .cli import OK

TARGET, NAME, HELP = "prices", "set", "record what a crop sells for at a market (provenance: user)"


def add_arguments(parser):
    parser.add_argument("variety", metavar="VARIETY")
    parser.add_argument("channel", metavar="CHANNEL", help="wholesale, retail or farmers-market")
    parser.add_argument("price", metavar="PRICE", help="US$ for --per-lb pounds")
    parser.add_argument("--per-lb", type=float, default=1.0, metavar="N", help="pounds the price is for (default 1)")
    parser.add_argument("--source", metavar="TEXT", help="where the price comes from")


def run(a, out):
    connection = db.connect(db.data_dir(a.data_dir))
    try:
        change = prices.set_price(connection, a.variety, a.channel, a.price, a.per_lb, a.source)
        if a.dry_run:
            connection.rollback()
        else:
            connection.commit()
    finally:
        connection.close()
    old_price, old_unit = change["old"]
    new_price, new_unit = change["new"]
    describe = lambda price, unit: "$%g for %g lb" % (price, unit) if price is not None else "(none)"
    out.info("%s %s %s: %s -> %s" % ("Would set" if a.dry_run else "Set", change["variety"],
                                     prices.CHANNEL_NAMES[change["channel"]], describe(old_price, old_unit or 1),
                                     describe(new_price, new_unit or 1)))
    if change["source"]:
        out.info("  source: " + change["source"])
    return OK
