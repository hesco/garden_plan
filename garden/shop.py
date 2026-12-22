"""`garden shop`: what to buy for the plan's best harvest (#72).

Bags by size (each planting in the size that suits it best; the most in use at once, less the bags you own), soil for
the new bags and the yearly top-up (its own section, #495), seed packets per variety, and the plants you buy rather than raise from seed,
with the week each is first needed. Count your bags once: `garden config set growing.bags_owned "5:12, 7:4"`.
Prices come from Settings and your recorded seed costs; anything without a price is listed, not guessed."""
import os

from . import config, db, model, paths
from .cli import OK, NOTHING
from .model import inputs as plan_inputs
from .model import shopping

TARGET, NAME, HELP = "shop", None, "what to buy for the plan: bags, soil, seed, plants"


def add_arguments(parser):
    parser.add_argument("--seeds-only", action="store_true", help="only the seed list")


def shopping_for_garden(data_folder):
    """The ShoppingList for a garden: its plan, and the bags it owns (garden.toml growing.bags_owned)."""
    workspace = paths._ws_of(data_folder)
    settings = config.read(os.path.join(workspace, paths.CONFIG_NAME)) if workspace else {}
    connection = db.connect(data_folder, readonly=True)
    try:
        inputs = plan_inputs.read_inputs(connection)
        results = model.calculate_from_inputs(inputs)
    finally:
        connection.close()
    return shopping.shopping_list(inputs, results, config.bags_owned(settings))


def money(value):
    return "${:,.2f}".format(value) if value is not None else "no price"


def run(a, out):
    root = db.data_dir(a.data_dir)
    shop = shopping_for_garden(root)
    if not (shop.bags or shop.seeds or shop.plants):
        out.info("Nothing to buy: no planting is enabled (bags_to_plant above 0).")
        return NOTHING
    if not a.seeds_only:
        print_bags(out, shop)
        print_soil(out, shop)
    print_seeds(out, shop)
    if not a.seeds_only:
        print_plants(out, shop)
        out.info("")
        print_budget(out, shop)
        out.info("Total with a researched price: %s" % money(shop.total_priced))
        if shop.total_estimated:
            estimated = [line for line in shop.seeds if line.estimate_from]
            out.info("Plus estimates: %s for %d TBD seed line(s) priced from a named variety of the same crop "
                     "(~ above); research them with `garden seed add URL`" % (money(shop.total_estimated),
                                                                              len(estimated)))
        if shop.missing_prices:
            out.info("Not priced, or estimated (%d): -v lists them" % len(shop.missing_prices))
            for line in shop.missing_prices:
                out.detail("  " + line)
    return OK


def print_bags(out, shop):
    out.info("Bags (each planting in the size it grows best in; the most in use at once)")
    out.info("  %-8s %7s %6s %7s %10s %10s  %s" % ("size", "needed", "owned", "to buy", "each", "cost", "first needed"))
    for line in shop.bags:
        out.info("  %-8s %7d %6d %7d %10s %10s  %s" % ("%g gal" % line.gallons, line.needed, line.owned, line.to_buy,
                                                     money(line.price_each), money(line.cost), line.first_needed))
    if not shop.owned_counted:
        out.info("  (owned: not counted yet: garden config set growing.bags_owned \"5:12, 7:4\")")
    out.info("")


def print_soil(out, shop):
    out.info("Soil (to fill the new bags, and to top up the bags in use each year)")
    out.info("  %-34s %8s %10s %10s  %s" % ("", "cu ft", "per cu ft", "cost", "first needed"))
    for line in shop.soil:
        out.info("  %-34s %8.1f %10s %10s  %s" % (line.purpose, line.cubic_feet, money(line.price_per_cu_ft),
                                                 money(line.cost), line.first_needed or ""))
    out.info("")


def print_budget(out, shop):
    out.info("Budget, with a researched price: bags %s, soil %s, seed %s"
             % (money(shop.budget["bags"]), money(shop.budget["soil"]), money(shop.budget["seed"])))


def print_seeds(out, shop):
    out.info("Seed (seeds to sow, with the overage on Settings)")
    for line in shop.seeds:
        if line.packets:
            count, packet = line.packets[0]
            buy = "%d x %s %s from %s (%s)" % (count, packet.get("packet_label") or "%s seeds" % packet["seed_count"],
                                              money(packet["price_usd"]), packet.get("vendor"),
                                              packet.get("observed_date"))
            if line.estimate_from:
                buy = "~ estimate, as %s: %s" % (line.estimate_from, buy)
        else:
            buy = line.note
        out.info("  %-44s %6d seeds  first sown %s  %s" % (line.variety[:44], line.seeds_needed, line.first_sowing, buy))


def print_plants(out, shop):
    if not shop.plants:
        return
    out.info("")
    out.info("Plants to buy (not raised from your own seed)")
    for line in shop.plants:
        out.info("  %-44s %4d %-17s needed by %s" % (line.variety[:44], line.quantity, line.kind, line.needed_by))
