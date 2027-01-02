"""The shopping list: what the plan needs for the best harvest, and what is left to buy (#72).

garden plans each planting in the bag size that suits it best (bag_size_preferred_gal), never in a smaller one to fit
what you already own. This module turns the enabled plantings into the things to buy:

- bags, by size: the most in use at once (a bag is reused once its planting is done), less the ones you own;
- soil for the new bags, and the yearly top-up of every bag in use;
- seed: seeds to sow per variety (with the overage on Settings), and the cheapest recorded packets that cover it;
- plants you do not raise from seed: bought starts, slips, crowns, tubers and cuttings, with the week each is needed.

Prices come from Settings (bags, soil) and the seed costs you recorded (`garden seed`). A "(variety TBD)" row with
no packet of its own borrows the price of a named variety of the same crop that has one, as an **estimate** (rule 8):
it is kept out of the researched total, shown separately, and says which variety it came from, so you can research a
packet for it (`garden seed add URL`) and update the plan. Anything else without a price is reported as missing. Plain functions over garden.model's results: `garden shop` prints them, a GUI shows them.
"""
import collections
import dataclasses
import datetime

from .numbers import number_or_zero, round_up

START_INDOORS = "start indoors"
SOWN_FROM_SEED = {"start indoors", "direct sow"}
BOUGHT_AS_PLANTS = {"slip": "slips", "crown": "crowns", "tuber": "tubers or cloves", "cutting": "cuttings"}


@dataclasses.dataclass
class BagLine:
    gallons: float
    needed: int                 # most in use at the same time
    owned: int                  # from garden.toml growing.bags_owned (0 when not counted)
    to_buy: int
    price_each: float           # None when Settings has no price for this size
    cost: float                 # None when there is no price
    first_needed: datetime.date


@dataclasses.dataclass
class SoilLine:
    purpose: str                # "for the new bags" or "yearly top-up of the bags in use"
    cubic_feet: float
    price_per_cu_ft: float      # None when Settings has no soil price
    cost: float                 # None when there is no price
    first_needed: datetime.date


@dataclasses.dataclass
class SeedLine:
    variety: str
    seeds_needed: int
    first_sowing: datetime.date
    packets: list               # [(count, {"vendor", "packet_label", "seed_count", "price_usd", "observed_date"})]
    cost: float                 # None when no recorded packet says how many seeds it holds
    note: str
    estimate_from: str = None   # a TBD row's price borrowed from this named variety: an estimate, not researched


@dataclasses.dataclass
class PlantLine:
    variety: str
    kind: str                   # "starts", "slips", "crowns", "tubers or cloves", "cuttings"
    quantity: int
    needed_by: datetime.date    # the earliest action date


@dataclasses.dataclass
class ShoppingList:
    bags: list
    soil_new_cu_ft: float
    soil_new_cost: float
    soil_topup_cu_ft: float
    soil_topup_cost: float
    seeds: list
    plants: list
    total_priced: float         # everything with a researched price
    missing_prices: list        # [text] what could not be priced
    owned_counted: bool         # False: garden.toml does not say how many bags you own
    total_estimated: float = 0  # seed priced from another variety of the same crop (estimate_from), not in the total
    soil: list = dataclasses.field(default_factory=list)      # [SoilLine]: soil as its own part of the budget (#495)
    budget: dict = dataclasses.field(default_factory=dict)    # {"bags", "soil", "seed"}: the total by part (#495)


def shopping_list(inputs, results, bags_owned=None):
    """The ShoppingList for the enabled plantings. bags_owned: {gallons: count} (garden.toml growing.bags_owned)."""
    rows = [(planting, calculated) for planting, calculated in zip(inputs.plantings, results.plantings)
            if number_or_zero(planting["bags_to_plant"]) > 0]
    owned = {float(gallons): count for gallons, count in (bags_owned or {}).items()}
    settings = inputs.settings
    week_starts = [week["week_start"] for week in results.budget["weeks"]]

    bags = bag_lines(rows, week_starts, owned, settings)
    cubic_feet_per_gallon = settings.gallons_to_cu_ft
    soil_new = sum(line.to_buy * line.gallons for line in bags) * cubic_feet_per_gallon
    soil_in_use = sum(line.needed * line.gallons for line in bags) * cubic_feet_per_gallon
    soil_topup = soil_in_use * settings.soil_topup_fraction
    seeds = seed_lines(rows, inputs.seed_costs)
    plants = plant_lines(rows, inputs.plantings)

    soil_price = settings.soil_cost_per_cu_ft or None
    soil = soil_lines(bags, soil_new, soil_topup, soil_price)

    missing = ["%g gal bags: no price on Settings" % line.gallons for line in bags if line.to_buy and line.cost is None]
    missing += ["soil %s: no price on Settings (soil_cost_per_cu_ft_usd)" % line.purpose
                for line in soil if line.cubic_feet and line.cost is None]
    missing += ["%s seed: %s" % (line.variety, line.note) for line in seeds if line.cost is None]
    missing += ["%s seed: estimated from %s; research a packet for it" % (line.variety, line.estimate_from)
                for line in seeds if line.estimate_from]
    missing += ["%s %s: buy locally (no price recorded)" % (line.variety, line.kind) for line in plants]

    budget = {"bags": sum(line.cost for line in bags if line.cost),
              "soil": sum(line.cost for line in soil if line.cost),
              "seed": sum(line.cost for line in seeds if line.cost and not line.estimate_from)}
    total = sum(budget.values())
    estimated = sum(line.cost for line in seeds if line.cost and line.estimate_from)

    return ShoppingList(
        bags=bags,
        soil_new_cu_ft=soil_new,
        soil_new_cost=soil_new * (soil_price or 0),
        soil_topup_cu_ft=soil_topup,
        soil_topup_cost=soil_topup * (soil_price or 0),
        seeds=seeds,
        plants=plants,
        total_priced=total,
        total_estimated=estimated,
        missing_prices=missing,
        owned_counted=bool(owned),
        soil=soil,
        budget=budget,
    )


def soil_lines(bags, new_cubic_feet, topup_cubic_feet, price_per_cu_ft):
    """Soil as bags and seed are: what to buy, what it costs, and when it is first needed (#495). The new bags are
    filled when the first of them goes into use; the top-up goes into the bags in use, from the first of them."""
    new_bags_first = min((line.first_needed for line in bags if line.to_buy and line.first_needed), default=None)
    in_use_first = min((line.first_needed for line in bags if line.needed and line.first_needed), default=None)

    def priced(cubic_feet):
        return cubic_feet * price_per_cu_ft if price_per_cu_ft else None

    return [SoilLine("for the new bags", new_cubic_feet, price_per_cu_ft, priced(new_cubic_feet), new_bags_first),
            SoilLine("yearly top-up of the bags in use", topup_cubic_feet, price_per_cu_ft, priced(topup_cubic_feet),
                     in_use_first)]


# ----------------------------------------------------------------------------------------------- bags
def bag_lines(rows, week_starts, owned, settings):
    """One line per bag size the plantings grow best in: the peak in use in any week of the plan. Listed by size,
    smallest first, to read against a store's shelf (#551; @hesco, in chat, 2026-12-24 14:42); a size no planting
    uses (Needed 0) is never listed, whatever is owned."""
    prices = {float(size.gallons): size.price_per_bag for size in settings.bag_sizes}
    in_bags = [(planting, calculated) for planting, calculated in rows
               if calculated["counts_in_budget"] == 1 and calculated["in_bag_date"] and calculated["harvest_window_end"]]
    sizes = sorted({float(calculated["bag_size_preferred_gal"]) for _, calculated in in_bags
                    if number_or_zero(calculated["bag_size_preferred_gal"]) > 0})
    lines = []
    for gallons in sizes:
        using = [(planting, calculated) for planting, calculated in in_bags
                 if float(number_or_zero(calculated["bag_size_preferred_gal"])) == gallons]
        needed = peak_in_use(using, week_starts)
        if not needed:
            continue
        to_buy = max(0, needed - owned.get(gallons, 0))
        price = prices.get(gallons)
        lines.append(BagLine(
            gallons=gallons, needed=needed, owned=owned.get(gallons, 0), to_buy=to_buy, price_each=price,
            cost=to_buy * price if price is not None else None,
            first_needed=min(calculated["in_bag_date"] for _, calculated in using)))
    return sorted(lines, key=lambda line: line.gallons)


def peak_in_use(rows, week_starts):
    """The most bags occupied in any one week (each planting from its in-bag date to its harvest end)."""
    peak = 0
    for week_start in week_starts:
        week_end = week_start + datetime.timedelta(days=6)
        in_use = sum(number_or_zero(planting["bags_to_plant"]) for planting, calculated in rows
                     if calculated["in_bag_date"] <= week_end and calculated["harvest_window_end"] >= week_start)
        peak = max(peak, in_use)
    return round_up(peak)


# ----------------------------------------------------------------------------------------------- seed
def seed_lines(rows, seed_costs):
    """Seeds to sow per variety, and the packets that cover them at the lowest recorded price."""
    needed = collections.defaultdict(int)
    first_sowing = {}
    for planting, calculated in rows:
        if planting["row_type"] not in SOWN_FROM_SEED or planting["start_method"] in BOUGHT_AS_PLANTS:
            continue                    # crowns or slips started in a tray are not seed
        variety = calculated["variety"]
        needed[variety] += int(number_or_zero(calculated["qty_to_plant"]))
        day = calculated["action_date"]
        if day and (variety not in first_sowing or day < first_sowing[variety]):
            first_sowing[variety] = day

    packets_by_variety = latest_packets(seed_costs)
    lines = []
    for variety in sorted(needed):
        packets, cost, note = cheapest_packets(needed[variety], packets_by_variety.get(variety, []))
        line = SeedLine(variety, needed[variety], first_sowing.get(variety), packets, cost, note)
        if not packets and is_to_be_decided(variety):
            borrow_a_price(line, packets_by_variety)
        lines.append(line)
    return chronological(lines, lambda line: line.first_sowing, lambda line: line.variety)


def is_to_be_decided(variety):
    return "TBD" in variety


def crop_of(variety):
    """'Kale (variety TBD)' -> 'kale'; 'Summer squash (bush, variety TBD)' -> 'summer squash'."""
    return variety.split(" (")[0].strip().lower()


def same_crop(tbd_variety, named_variety):
    """A named variety of the TBD row's crop: 'Kale 'Dwarf Siberian'' for 'Kale (variety TBD)', 'Good King Henry' for
    'Good King Henry (variety TBD)', 'Mustard 'Japanese Giant Red'' for 'Mustard greens (variety TBD)' (same first
    word). Never another TBD row."""
    if is_to_be_decided(named_variety):
        return False
    crop = crop_of(tbd_variety)
    name = named_variety.lower()
    return name == crop or name.startswith(crop + " ") or name.split(" ")[0] == crop.split(" ")[0]


def borrow_a_price(line, packets_by_variety):
    """Price a TBD row from the cheapest cover among named varieties of its crop, marked as an estimate."""
    best = None
    for named_variety, packets in sorted(packets_by_variety.items()):
        if not same_crop(line.variety, named_variety):
            continue
        packets_used, cost, _ = cheapest_packets(line.seeds_needed, packets)
        if best is None or cost < best[1]:
            best = (packets_used, cost, named_variety)
    if best is None:
        return
    line.packets, line.cost, line.estimate_from = best
    count, packet = line.packets[0]
    line.note = ("estimate: priced from %s (%s, %s); research a packet for this variety (garden seed add URL)"
                 % (best[2], packet.get("vendor"), packet.get("observed_date")))


def latest_packets(seed_costs):
    """{variety: [packet]}: the most recent observation of each vendor's packet size, with a seed count and price."""
    latest = {}
    for cost in seed_costs:
        if not cost.get("variety") or not cost.get("price_usd") or not cost.get("seed_count"):
            continue
        key = (cost["variety"], cost.get("vendor"), cost.get("packet_label") or cost.get("seed_count"))
        if key not in latest or str(cost.get("observed_date") or "") > str(latest[key].get("observed_date") or ""):
            latest[key] = cost
    by_variety = collections.defaultdict(list)
    for (variety, _, _), cost in latest.items():
        by_variety[variety].append(cost)
    return by_variety


def cheapest_packets(seeds_needed, packets):
    """([(count, packet)], cost, note): the cheapest way to cover seeds_needed with whole packets of one kind."""
    if not packets:
        return [], None, "no packet recorded for this variety (garden seed fetch)"
    best = None
    for packet in packets:
        count = max(1, -(-seeds_needed // int(packet["seed_count"])))       # whole packets, rounded up
        cost = count * float(packet["price_usd"])
        if best is None or cost < best[1]:
            best = ([(count, packet)], cost)
    return best[0], best[1], ""


# ----------------------------------------------------------------------------------------------- plants
def plant_lines(rows, all_plantings):
    """Plants bought rather than raised from your own seed: transplants with no indoor seed row, and slips,
    crowns, tubers, cloves and cuttings."""
    started_indoors = {planting["planting_id"] for planting in all_plantings if planting["row_type"] == START_INDOORS}
    totals = collections.OrderedDict()
    for planting, calculated in rows:
        method = planting["start_method"]
        if method in BOUGHT_AS_PLANTS and planting["row_type"] != START_INDOORS:
            kind = BOUGHT_AS_PLANTS[method]
        elif planting["row_type"] == "transplant" and planting["planting_id"] not in started_indoors:
            kind = "starts"
        else:
            continue
        key = (calculated["variety"], kind)
        quantity, needed_by = totals.get(key, (0, None))
        day = calculated["action_date"]
        totals[key] = (quantity + int(number_or_zero(calculated["qty_to_plant"])),
                       day if needed_by is None or (day and day < needed_by) else needed_by)
    lines = [PlantLine(variety, kind, quantity, needed_by)
             for (variety, kind), (quantity, needed_by) in totals.items()]
    return chronological(lines, lambda line: line.needed_by, lambda line: (line.variety, line.kind))


# ----------------------------------------------------------------------------------------------- order
def chronological(lines, date_of, then_by):
    """Lines in the order you act on them: earliest date first; lines on the same day by then_by (size or name);
    lines with no date at the end, so they are not mistaken for the most urgent."""
    def order(line):
        day = date_of(line)
        return (day is None, day or datetime.date.max, then_by(line))
    return sorted(lines, key=order)
