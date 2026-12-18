"""The Budget sheet: bags and soil to buy, what the harvest is worth, and a week-by-week view.

A bag is occupied from the day its planting goes in (in_bag_date) to the end of its harvest window. The most bags of
each size occupied in any one week is how many to buy; bags are reused between plantings. Pounds harvested in a week
spread each planting's expected yield evenly over its harvest window.
"""
import datetime

from .numbers import number_or_zero, round_half_away_from_zero
from .plantings import START_INDOORS

WEEKS_SHOWN = 79
PRICE_KINDS = {                     # report column suffix: planting price column
    "wholesale": "price_wholesale_per_lb",
    "retail": "price_retail_per_lb",
    "farmers_market": "price_farmers_market_per_lb",
}
VALUE_COLUMNS = {
    "wholesale": "est_value_wholesale_usd",
    "retail": "est_value_retail_usd",
    "farmers_market": "est_value_farmers_market_usd",
}


KEPT_OVER_WINTER = "kept over winter"


def grown_as_perennial(annual_perennial):
    """Whether a variety's harvest counts as a perennial's (#279): a perennial, or a tender perennial the gardener
    keeps over winter (`garden crops set VARIETY annual_perennial "tender perennial (kept over winter)"`). A tender
    perennial with no such answer counts as an annual, as it's grown by most (@hesco, 2026-12-16)."""
    text = str(annual_perennial or "").strip().lower()
    return text.startswith("perennial") or (text.startswith("tender perennial") and KEPT_OVER_WINTER in text)


def counted_as_annual_by_default(annual_perennial):
    """A tender perennial counted as an annual only because the gardener hasn't said how they grow it (#279 Q3)."""
    text = str(annual_perennial or "").strip().lower()
    return text.startswith("tender perennial") and KEPT_OVER_WINTER not in text


def calculate_budget(inputs, calculated_rows, weeks=WEEKS_SHOWN):
    """{"weeks": [...], "bag_sizes": [...], "bag_totals": {...}, "summary": {...}, "value": {...}}."""
    settings = inputs.settings
    plantings = inputs.plantings
    bag_size_gallons = [size.gallons for size in settings.bag_sizes]

    week_rows = []
    for week_number in range(weeks):
        week_start = inputs.budget_first_week + datetime.timedelta(weeks=week_number)
        week_rows.append(budget_week(week_start, plantings, calculated_rows, bag_size_gallons))

    bag_rows = [bag_size_row(size, week_rows, settings) for size in settings.bag_sizes]
    bag_totals = {column: sum(row[column] for row in bag_rows)
                  for column in ("peak_bags_in_use", "bag_cost", "soil_cu_ft", "soil_cost", "total_cost")}

    return {
        "weeks": week_rows,
        "bag_sizes": bag_rows,
        "bag_totals": bag_totals,
        "summary": summary(plantings, calculated_rows, week_rows, bag_totals, settings),
        "value": harvest_value(calculated_rows, bag_totals["total_cost"]),
    }


# --------------------------------------------------------------------------------------------- one week
def budget_week(week_start, plantings, calculated_rows, bag_size_gallons):
    week_last_day = week_start + datetime.timedelta(days=6)
    row = {"week_start": week_start}

    bags_in_use_total = 0
    for gallons in bag_size_gallons:
        bags = sum(number_or_zero(planting["bags_to_plant"])
                   for planting, calculated in zip(plantings, calculated_rows)
                   if occupies_a_bag_on(calculated, week_start) and calculated["bag_size_preferred_gal"] == gallons)
        row["bags_in_use_%s_gal" % _gallons_label(gallons)] = bags
        bags_in_use_total += bags
    row["bags_in_use_total"] = bags_in_use_total

    row["food_crops_in_harvest"] = sum(
        1 for planting, calculated in zip(plantings, calculated_rows)
        if calculated["counts_in_budget"] == 1
        and calculated["food_crop"] == "yes"
        and number_or_zero(planting["bags_to_plant"]) > 0
        and calculated["first_harvest_date"] is not None
        and calculated["first_harvest_date"] <= week_start <= calculated["harvest_window_end"])
    row["harvest_check"] = "GAP" if row["food_crops_in_harvest"] == 0 else "ok"

    pounds = 0.0
    perennial_pounds = 0.0
    value = dict.fromkeys(PRICE_KINDS, 0.0)
    for calculated in calculated_rows:
        harvested = pounds_harvested_between(calculated, week_start, week_last_day)
        pounds += harvested
        if grown_as_perennial(calculated["annual_perennial"]):
            perennial_pounds += harvested
        for kind, price_column in PRICE_KINDS.items():
            value[kind] += harvested * calculated[price_column]

    row["projected_harvest_lb"] = round_half_away_from_zero(pounds, 1)

    # perennials' pounds and annuals' (#279), so the two parts add up to the week's rounded total
    row["projected_harvest_perennial_lb"] = round_half_away_from_zero(perennial_pounds, 1)
    row["projected_harvest_annual_lb"] = round_half_away_from_zero(
        row["projected_harvest_lb"] - row["projected_harvest_perennial_lb"], 1)
    for kind in PRICE_KINDS:
        row["projected_value_%s_usd" % kind] = round_half_away_from_zero(value[kind], 2)
    return row


def occupies_a_bag_on(calculated, day):
    in_bag = calculated["in_bag_date"]
    if calculated["counts_in_budget"] != 1 or in_bag is None or calculated["harvest_window_end"] is None:
        return False
    return in_bag <= day <= calculated["harvest_window_end"]


def pounds_harvested_between(calculated, first_day, last_day):
    """The planting's pounds per day x the days of its harvest window that fall between first_day and last_day."""
    if calculated["counts_in_budget"] != 1 or calculated["first_harvest_date"] is None:
        return 0.0
    overlap_start = max(calculated["first_harvest_date"], first_day)
    overlap_end = min(calculated["harvest_window_end"], last_day)
    days = max(0, (overlap_end - overlap_start).days + 1)
    return days * calculated["calc_lb_per_day"]


# ----------------------------------------------------------------------------------- bags, soil, summary
def bag_size_row(size, week_rows, settings):
    column = "bags_in_use_%s_gal" % _gallons_label(size.gallons)
    peak = max((row[column] for row in week_rows), default=0)
    soil_cu_ft = peak * size.gallons * settings.gallons_to_cu_ft
    soil_cost = soil_cu_ft * settings.soil_cost_per_cu_ft
    return {
        "bag_size_gal": size.gallons,
        "peak_bags_in_use": peak,
        "price_per_bag": size.price_per_bag,
        "bag_cost": peak * size.price_per_bag,
        "soil_cu_ft": soil_cu_ft,
        "soil_cost": soil_cost,
        "total_cost": peak * size.price_per_bag + soil_cost,
    }


def summary(plantings, calculated_rows, week_rows, bag_totals, settings):
    """The figures under the Budget's bag table. yield_after_weekly_view_lb counts every planting; the workbook's
    formula stopped at sheet row 227 (no difference in the 2027 plan, where the rows below have no yield)."""
    projected_pounds = sum(row["projected_harvest_lb"] for row in week_rows)
    perennial_pounds = sum(row["projected_harvest_perennial_lb"] for row in week_rows)
    total_yield = sum(number_or_zero(calculated["est_total_yield_lb"]) for calculated in calculated_rows)
    return {
        "indoor_start_pairs_out_of_sync": sum(
            1 for planting, calculated in zip(plantings, calculated_rows)
            if planting["row_type"] == START_INDOORS and str(calculated["pair_check"] or "").startswith("MISMATCH")),
        "annual_soil_topup_cost": bag_totals["soil_cost"] * settings.soil_topup_fraction,
        "weeks_with_no_food_harvest": sum(1 for row in week_rows if row["harvest_check"] == "GAP"),
        "weeks_in_plan": len(week_rows),
        "projected_harvest_lb": projected_pounds,
        "yield_after_weekly_view_lb": total_yield - projected_pounds,
        "projected_harvest_perennial_lb": perennial_pounds,
        "perennial_share": perennial_pounds / projected_pounds if projected_pounds else None,
        "counted_as_annual_by_default": counted_as_annual_by_default_names(plantings, calculated_rows),
        "harvest_lag_weeks": harvest_lag_weeks(plantings, calculated_rows),
    }


def counted_as_annual_by_default_names(plantings, calculated_rows):
    """The enabled tender perennials counted as annuals because the gardener hasn't said how they grow them (#279),
    as one text ("A; B"), so the summary stays a table of single values."""
    return "; ".join(sorted({calculated["variety"] for planting, calculated in zip(plantings, calculated_rows)
                   if calculated["counts_in_budget"] == 1
                   and number_or_zero(planting["bags_to_plant"]) > 0
                   and counted_as_annual_by_default(calculated["annual_perennial"])}))


def harvest_lag_weeks(plantings, calculated_rows):
    """About how many weeks harvest follows bags in use (#274 Q4): the time from bag to first harvest, averaged over
    the enabled annual plantings and weighted by their bags. An estimate. Perennials are left out: an established
    bed went into its bags years before the harvest shown. None when no planting has both dates."""
    weighted_days = 0.0
    bags_counted = 0.0
    for planting, calculated in zip(plantings, calculated_rows):
        bags = number_or_zero(planting["bags_to_plant"])
        has_dates = calculated["in_bag_date"] is not None and calculated["first_harvest_date"] is not None
        if calculated["counts_in_budget"] != 1 or bags <= 0 or not has_dates:
            continue
        if grown_as_perennial(calculated["annual_perennial"]):
            continue

        weighted_days += bags * (calculated["first_harvest_date"] - calculated["in_bag_date"]).days
        bags_counted += bags

    if not bags_counted:
        return None
    return round_half_away_from_zero(weighted_days / bags_counted / 7, 0)


def harvest_value(calculated_rows, bag_and_soil_cost):
    """What the enabled plantings' harvest is worth at each kind of price, and how much of it has no price."""
    total_yield = sum(number_or_zero(calculated["est_total_yield_lb"]) for calculated in calculated_rows)
    soil_gallons = sum(number_or_zero(calculated["soil_gal"]) for calculated in calculated_rows)
    value = {}
    for kind, value_column in VALUE_COLUMNS.items():
        worth = sum(number_or_zero(calculated[value_column]) for calculated in calculated_rows)
        worth_in_bags = sum(number_or_zero(calculated[value_column]) for calculated in calculated_rows
                            if number_or_zero(calculated["soil_gal"]) > 0)
        unpriced_pounds = sum(number_or_zero(calculated["est_total_yield_lb"]) for calculated in calculated_rows
                              if calculated["est_total_yield_lb"] is not None and calculated[PRICE_KINDS[kind]] == 0)
        value[kind] = {
            "value_of_enabled_plantings": worth,
            "revenue_per_soil_gallon": worth_in_bags / soil_gallons if soil_gallons else None,
            "bag_and_soil_cost": bag_and_soil_cost,
            "value_minus_cost": worth - bag_and_soil_cost,
            "harvest_with_no_price_lb": unpriced_pounds,
            "share_of_harvest_with_a_price": 1 - unpriced_pounds / total_yield if total_yield else None,
        }
    value["farmers_market"]["placeholder_value"] = sum(
        number_or_zero(calculated["est_value_farmers_market_usd"]) for calculated in calculated_rows
        if calculated["price_farmers_market_basis"] == "placeholder")
    return value


def _gallons_label(gallons):
    return ("%g" % gallons).replace(".", "_")
