"""The Market Prices sheet's calculated columns: price per pound, and a farmers-market placeholder where there is none.

Each crop may have a wholesale, a retail and a farmers-market price, each as a price per sale unit and the pounds in
that unit. Where a crop has a wholesale price but no farmers-market price, the farmers-market price is estimated as
wholesale x the average farmers-market/wholesale ratio of the crops that have both. That estimate is labelled
"PLACEHOLDER" wherever it shows (rule 8: estimates are never passed off as researched).
"""
import statistics

from .numbers import is_blank, is_number, round_half_away_from_zero

PRICED_AS_ANOTHER_CROP = "priced as"      # a wholesale source that borrowed another crop's price: left out of the ratio


def calculate_market_prices(market_prices):
    """([calculated row per crop], ratio statistics dict)."""
    rows = [per_pound_prices(price) for price in market_prices]

    ratios = [row["farmers_market_to_wholesale_ratio"] for row in rows
              if row["farmers_market_to_wholesale_ratio"] is not None]
    statistics_of_ratios = ratio_statistics(ratios)
    average_ratio = statistics_of_ratios["average"]

    for row in rows:
        add_farmers_market_placeholder(row, average_ratio)
    return rows, statistics_of_ratios


def per_pound_prices(price):
    wholesale = price_per_pound(price["wholesale_price_usd"], price["wholesale_unit_lb"])
    retail = price_per_pound(price["retail_price_usd"], price["retail_unit_lb"])
    farmers_market = price_per_pound(price["farmers_market_price_usd"], price["farmers_market_unit_lb"])

    ratio = None
    source = str(price["wholesale_source"] or "").lower()
    if is_number(farmers_market) and is_number(wholesale) and PRICED_AS_ANOTHER_CROP not in source:
        ratio = farmers_market / wholesale

    return {
        "variety": price["variety"],
        "wholesale_usd_per_lb": wholesale,
        "retail_usd_per_lb": retail,
        "farmers_market_usd_per_lb": farmers_market,
        "farmers_market_to_wholesale_ratio": ratio,
    }


def price_per_pound(price, pounds_in_unit):
    if is_blank(price) or is_blank(pounds_in_unit):
        return None
    return price / pounds_in_unit


def two_decimals(value):
    """4.225 -> "4.23": rounded half away from zero, as the spreadsheet's TEXT(value; "0.00") writes it."""
    return "%.2f" % round_half_away_from_zero(value, 2)


def ratio_statistics(ratios):
    """The figures shown beside the Market Prices table; average is the one the placeholders use."""
    if not ratios:
        return {"average": None, "count": 0, "median": None, "lowest": None, "highest": None}
    return {
        "average": statistics.fmean(ratios),
        "count": len(ratios),
        "median": statistics.median(ratios),
        "lowest": min(ratios),
        "highest": max(ratios),
    }


def add_farmers_market_placeholder(row, average_ratio):
    """farmers_market_PLACEHOLDER_usd_per_lb, farmers_market_basis and farmers_market_effective_usd_per_lb."""
    researched = row["farmers_market_usd_per_lb"]
    wholesale = row["wholesale_usd_per_lb"]

    placeholder = None
    if not is_number(researched) and is_number(wholesale) and average_ratio is not None:
        placeholder = round_half_away_from_zero(average_ratio * wholesale, 2)

    if is_number(researched):
        basis = "market data"
        effective = researched
    elif placeholder is not None:
        basis = "PLACEHOLDER: %s x wholesale $%s/lb" % (two_decimals(average_ratio), two_decimals(wholesale))
        effective = placeholder
    else:
        basis = None
        effective = None

    row["farmers_market_PLACEHOLDER_usd_per_lb"] = placeholder
    row["farmers_market_basis"] = basis
    row["farmers_market_effective_usd_per_lb"] = effective
