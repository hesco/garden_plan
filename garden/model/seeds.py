"""Small calculated columns on Seed costs, Seed vendors, Varieties and Settings."""
from .numbers import is_blank, is_number, number_or_zero
from .plantings import START_INDOORS, variety_of

GRAMS_PER_OUNCE = 28.349523


def calculate_seed_costs(seed_costs):
    """Price per 1000 seeds, per ounce, and which observation is the latest for its variety and vendor."""
    latest_date = {}
    for cost in seed_costs:
        key = (cost["variety"], cost["vendor"])
        if not is_blank(cost["observed_date"]):
            latest_date[key] = max(latest_date.get(key, ""), str(cost["observed_date"]))

    rows = []
    for cost in seed_costs:
        price = cost["price_usd"]
        seed_count = cost["seed_count"]
        weight_g = cost["weight_g"]
        rows.append({
            "usd_per_1000_seeds": (price / seed_count * 1000
                                   if is_number(seed_count) and seed_count > 0 and is_number(price) else None),
            "usd_per_oz": (price / weight_g * GRAMS_PER_OUNCE
                           if is_number(weight_g) and weight_g > 0 and is_number(price) else None),
            "latest_for_vendor": latest_marker(cost, latest_date),
        })
    return rows


def latest_marker(cost, latest_date):
    if is_blank(cost["variety"]):
        return None
    is_latest = str(cost["observed_date"]) == latest_date.get((cost["variety"], cost["vendor"]))
    return "latest" if is_latest else None


def calculate_vendor_counts(seed_vendors, seed_costs):
    """{vendor: number of price observations recorded}."""
    return {vendor["vendor"]: sum(1 for cost in seed_costs if cost["vendor"] == vendor["vendor"])
            for vendor in seed_vendors}


def calculate_variety_counts(varieties, plantings):
    """{variety: (planting rows, bags enabled)}; bags of seed started indoors are not counted twice."""
    counts = {}
    for variety in varieties:
        rows = [planting for planting in plantings if variety_of(planting["species_variety"]) == variety]
        bags = sum(number_or_zero(planting["bags_to_plant"]) for planting in rows
                   if planting["row_type"] != START_INDOORS)
        counts[variety] = (len(rows), bags)
    return counts


def nominal_soil_cu_ft(settings):
    """{bag size in gallons: cubic feet of soil it holds}."""
    return {size.gallons: size.gallons * settings.gallons_to_cu_ft for size in settings.bag_sizes}
