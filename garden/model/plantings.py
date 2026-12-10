"""The Plantings sheet's calculated columns, one planting at a time.

Each planting row is an action on a date: start seed indoors, transplant, or sow (or plant a slip, crown, tuber ...)
straight into a bag. Its date is the anchor date (last spring frost, first fall frost, plan start) plus an offset.
From that date follow emergence, the first harvest and the end of the harvest window, slowed down by cold soil and
by the short days of winter. Yields and values follow from bags x plants per bag x pounds per plant.

The calculated values carry the workbook's column names (est_total_yield_lb, in_bag_date ...), so they can be checked
against the sheet and shown under the names gardeners already know.
"""
import datetime

from .numbers import (as_text, is_blank, iso_week_label, number_or_zero, round_half_away_from_zero, round_up)

START_INDOORS = "start indoors"
SPREADSHEET_DAY_ZERO = datetime.date(1899, 12, 30)     # day numbers count from here
DIRECT_SOW = "direct sow"
TRANSPLANT = "transplant"
DIRECT = "direct"
PLANTED_AS_A_PLANT = ("transplant", "slip", "cutting", "crown")    # start methods that go into the bag as a plant

SEASON_BY_MONTH = {1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring", 6: "summer",
                   7: "summer", 8: "summer", 9: "fall", 10: "fall", 11: "fall", 12: "winter"}

# Variety facts copied onto each planting row: {planting column: varieties column}
VARIETY_FACTS = {
    "annual_perennial": "annual_perennial",
    "planting_depth_in": "planting_depth_in",
    "bag_size_min_gal": "bag_size_min_gal",
    "bag_size_preferred_gal": "bag_size_preferred_gal",
    "root_depth_in": "root_depth_in",
    "spacing_in": "spacing_in",
    "thin_to_in": "thin_to_in",
    "plants_per_bag": "plants_per_bag",
    "days_to_germinate": "days_to_germinate",
    "harvest_type": "harvest_type",
    "cold_hardy_to_F": "cold_hardy_to_F",
    "bolt_risk_temp_F": "bolt_risk_temp_F",
    "heat_tolerance_F": "heat_tolerance_F",
    "sun_hours_needed": "sun_hours_needed",
    "sun_fit_6hr": "sun_fit_6hr",
    "needs_push_into_sun": "needs_push_into_sun",
    "est_yield_lb_per_plant": "est_yield_lb_per_plant",
    "food_crop": "food_crop",
    "date_confidence": "date_confidence",
}


def variety_of(species_variety):
    """'Kale (variety TBD) — starts' -> 'Kale (variety TBD)': the key into Varieties and Market Prices."""
    return str(species_variety).split(" — ")[0]


def calculate_plantings(inputs, prices_by_variety):
    """[dict of calculated columns] for every planting, in plan order.

    prices_by_variety: {variety: calculated Market Prices row} (see prices.py)."""
    rows = [calculate_planting(planting, inputs, prices_by_variety) for planting in inputs.plantings]
    add_pair_checks(inputs.plantings, rows)
    return rows


def calculate_planting(planting, inputs, prices_by_variety):
    settings = inputs.settings
    row_type = planting["row_type"]
    starts_indoors = row_type == START_INDOORS
    variety = variety_of(planting["species_variety"])
    facts = inputs.varieties.get(variety, {})

    calculated = {"variety": variety}
    for planting_column, variety_column in VARIETY_FACTS.items():
        calculated[planting_column] = blank_to_none(facts.get(variety_column))

    calculated["days_to_harvest"] = first_given(planting["days_to_harvest_override"], facts.get("days_to_harvest"))
    calculated["harvest_window_days"] = first_given(planting["harvest_window_days_override"],
                                                    facts.get("harvest_window_days"))
    calculated["indoor_lead_days"] = indoor_lead_days(planting, facts)
    calculated["winter_slowdown_applies"] = ("n/a" if starts_indoors
                                             else blank_to_none(facts.get("winter_slowdown_applies")))

    calculated.update(action_dates(planting, settings, calculated["indoor_lead_days"]))
    calculated.update(growing_dates(planting, settings, calculated))
    calculated.update(quantities(planting, settings, calculated))
    calculated.update(values(planting, calculated, prices_by_variety.get(variety)))

    calculated["bag_size_min_pref_gal"] = "%s / %s" % (as_text(calculated["bag_size_min_gal"]),
                                                       as_text(calculated["bag_size_preferred_gal"]))
    calculated.update(harvest_serials(starts_indoors, calculated))
    return calculated


def harvest_serials(starts_indoors, calculated):
    """The harvest window as spreadsheet day numbers, for the per-variety charts: 0 on start-indoors rows, which
    harvest nothing themselves; blank when there is no harvest date."""
    def serial(date):
        if starts_indoors:
            return 0
        return None if date is None else (date - SPREADSHEET_DAY_ZERO).days

    return {"calc_first_serial": serial(calculated["first_harvest_date"]),
            "calc_end_serial": serial(calculated["harvest_window_end"])}


# ------------------------------------------------------------------------------------------------ the action date
def indoor_lead_days(planting, facts):
    """Days between starting seed indoors and transplanting it: the override, else the variety's figure (0 if blank)
    for start-indoors and transplant rows; 0 for everything else."""
    if not is_blank(planting["indoor_lead_days_override"]):
        return planting["indoor_lead_days_override"]
    if planting["row_type"] in (START_INDOORS, TRANSPLANT):
        return number_or_zero(facts.get("indoor_lead_days"))
    return 0


def action_dates(planting, settings, lead_days):
    """When this row's action happens: start indoors, transplant or direct sow (only one of them applies).

    The anchor date plus the offset, minus the indoor lead for seed started indoors. A recorded actual planting date
    (planted_date_actual) replaces whichever of the three applies."""
    anchor_date = settings.anchor_dates.get(planting["anchor"])
    offset = datetime.timedelta(days=number_or_zero(planting["offset_days"]))
    starts_indoors = planting["row_type"] == START_INDOORS
    goes_in_as_a_plant = planting["start_method"] in PLANTED_AS_A_PLANT and not starts_indoors

    start_indoors_date = transplant_date = direct_sow_date = None
    if anchor_date is not None:
        if starts_indoors:
            start_indoors_date = anchor_date + offset - datetime.timedelta(days=lead_days)
        elif goes_in_as_a_plant:
            transplant_date = anchor_date + offset
        else:
            direct_sow_date = anchor_date + offset

    actual = planting["planted_date_actual"]
    if not is_blank(actual):
        actual = datetime.date.fromisoformat(str(actual)[:10])
        start_indoors_date = actual if start_indoors_date else None
        transplant_date = actual if transplant_date else None
        direct_sow_date = actual if direct_sow_date else None

    action_date = start_indoors_date or transplant_date or direct_sow_date
    return {
        "start_indoors_date": start_indoors_date,
        "transplant_date": transplant_date,
        "direct_sow_date": direct_sow_date,
        "action_date": action_date,
        "season": SEASON_BY_MONTH[action_date.month] if action_date else None,
        "calendar_key": calendar_key(action_date, planting["species_variety"]),
        "in_bag_date": None if starts_indoors else (transplant_date or direct_sow_date),
    }


def calendar_key(action_date, species_variety):
    """'2027-W12|2027-03-20|Kale (variety TBD) — starts': sorts the plan by week, date and name."""
    if action_date is None:
        return None
    return "%s|%s|%s" % (iso_week_label(action_date), action_date.isoformat(), species_variety)


# ------------------------------------------------------------------------------- from the bag to the harvest
def growing_dates(planting, settings, calculated):
    """Emergence, first harvest and end of harvest for a planting in a bag (nothing for seed started indoors)."""
    if planting["row_type"] == START_INDOORS:
        return dict.fromkeys(["cold_germ_extra_days", "est_emergence_date", "winter_growth_delay_days",
                              "first_harvest_date", "harvest_window_end", "bag_weeks_occupied"])

    in_bag = calculated["in_bag_date"]
    if in_bag is None:              # no anchor date: nothing to count from
        return dict.fromkeys(["cold_germ_extra_days", "est_emergence_date", "winter_growth_delay_days",
                              "first_harvest_date", "harvest_window_end", "bag_weeks_occupied"])
    slows_in_winter = calculated["winter_slowdown_applies"] == "yes"
    sown_in_place = planting["start_method"] == DIRECT
    days_to_germinate = calculated["days_to_germinate"]

    extra_germination_days = 0
    if sown_in_place and slows_in_winter:
        extra_germination_days = cold_soil_extra_days(days_to_germinate, in_bag, settings)

    emergence = None
    if sown_in_place:
        emergence = in_bag + datetime.timedelta(days=number_or_zero(days_to_germinate) + extra_germination_days)

    days_to_harvest = number_or_zero(calculated["days_to_harvest"])
    growth_starts = in_bag + datetime.timedelta(days=extra_germination_days)
    winter_delay = 0
    if slows_in_winter:
        winter_delay = winter_growth_delay_days(growth_starts, days_to_harvest, settings)

    first_harvest = growth_starts + datetime.timedelta(days=days_to_harvest + winter_delay)
    harvest_end = first_harvest + datetime.timedelta(days=number_or_zero(calculated["harvest_window_days"]))
    return {
        "cold_germ_extra_days": extra_germination_days,
        "est_emergence_date": emergence,
        "winter_growth_delay_days": winter_delay,
        "first_harvest_date": first_harvest,
        "harvest_window_end": harvest_end,
        "bag_weeks_occupied": round_half_away_from_zero((harvest_end - in_bag).days / 7, 1),
    }


def cold_soil_extra_days(days_to_germinate, sown_on, settings):
    """Extra days seed takes to come up in cold soil: days_to_germinate assumes warm soil; each month has a
    multiplier on Settings (2.5 in January: two and a half times as long, so 1.5 x days_to_germinate extra)."""
    multiplier = settings.germination_multiplier[sown_on.month]
    return round_half_away_from_zero(number_or_zero(days_to_germinate) * (multiplier - 1))


def winter_growth_delay_days(growth_starts, days_to_harvest, settings):
    """Days added to the time to harvest because growth slows during the winter stalls on Settings.

    In a stall the plant grows at winter_growth_factor of its normal pace (0.3 = 30 %). For each stall the delay is the
    smaller of two limits:
      - the growing days still due when the stall begins, stretched by the slow pace: due x (1 / factor - 1);
      - the stall days the plant actually spends growing, times the time lost per stall day: days x (1 - factor)."""
    factor = settings.winter_growth_factor
    delay = 0.0
    for stall_start, stall_end in settings.winter_stalls:
        days_before_stall = max(0, (stall_start - growth_starts).days)
        growing_days_due_in_stall = max(0, days_to_harvest - days_before_stall)
        stall_days_spent_growing = max(0, (stall_end - max(growth_starts, stall_start)).days)
        delay += min(growing_days_due_in_stall * (1 / factor - 1), stall_days_spent_growing * (1 - factor))
    return round_half_away_from_zero(delay)


# ------------------------------------------------------------------------------------- quantities and yield
def quantities(planting, settings, calculated):
    """Seeds or plants to put in, the expected harvest, and the numbers the Budget and Weekly sheets add up."""
    bags = number_or_zero(planting["bags_to_plant"])
    starts_indoors = planting["row_type"] == START_INDOORS
    plants_per_bag = number_or_zero(calculated["plants_per_bag"])

    sown_from_seed = planting["row_type"] in (START_INDOORS, DIRECT_SOW)
    overage = settings.seed_overage_factor if sown_from_seed else 1
    quantity_to_plant = round_up(plants_per_bag * bags * overage)

    if starts_indoors or calculated["first_harvest_date"] is None:
        total_yield = None
        pounds_per_day = 0
    else:
        pounds_per_plant = number_or_zero(calculated["est_yield_lb_per_plant"])
        total_yield = round_half_away_from_zero(plants_per_bag * bags * pounds_per_plant, 1)
        harvest_days = (calculated["harvest_window_end"] - calculated["first_harvest_date"]).days + 1
        pounds_per_day = total_yield / harvest_days

    soil_gallons = None
    if not starts_indoors and bags > 0:
        soil_gallons = bags * number_or_zero(calculated["bag_size_preferred_gal"])

    return {
        "qty_to_plant": quantity_to_plant,
        "est_total_yield_lb": total_yield,
        "counts_in_budget": 0 if starts_indoors else 1,
        "calc_lb_per_day": pounds_per_day,
        "soil_gal": soil_gallons,
    }


def values(planting, calculated, prices):
    """Prices per pound for the variety (0 when there is none) and what the expected harvest is worth."""
    prices = prices or {}
    wholesale = number_or_zero(prices.get("wholesale_usd_per_lb"))
    retail = number_or_zero(prices.get("retail_usd_per_lb"))
    farmers_market = number_or_zero(prices.get("farmers_market_effective_usd_per_lb"))
    total_yield = calculated["est_total_yield_lb"]

    def worth(price):
        return None if total_yield is None else round_half_away_from_zero(total_yield * price, 2)

    basis = prices.get("farmers_market_basis") or ""
    if basis.startswith("PLACEHOLDER"):
        basis = "placeholder"
    elif basis:
        basis = "market"

    return {
        "price_wholesale_per_lb": wholesale,
        "price_retail_per_lb": retail,
        "price_farmers_market_per_lb": farmers_market,
        "est_value_wholesale_usd": worth(wholesale),
        "est_value_retail_usd": worth(retail),
        "est_value_farmers_market_usd": worth(farmers_market),
        "price_farmers_market_basis": basis,
    }


# ------------------------------------------------------------------------------------------------ pair check
def add_pair_checks(plantings, rows):
    """pair_check: seed started indoors and its transplant row share a planting_id and must have the same bags.

    Blank for rows without a partner; "ok" when they match; otherwise what to change."""
    bags_by_id, rows_by_id = {}, {}
    for planting in plantings:
        planting_id = planting["planting_id"]
        bags_by_id[planting_id] = bags_by_id.get(planting_id, 0) + number_or_zero(planting["bags_to_plant"])
        rows_by_id[planting_id] = rows_by_id.get(planting_id, 0) + 1

    for planting, row in zip(plantings, rows):
        planting_id = planting["planting_id"]
        if rows_by_id[planting_id] < 2:
            row["pair_check"] = None
            continue

        own_bags = number_or_zero(planting["bags_to_plant"])
        partner_bags = bags_by_id[planting_id] - own_bags
        other_row = "starts row" if planting["row_type"] == START_INDOORS else "seed row"
        if own_bags == partner_bags:
            row["pair_check"] = "ok"
        elif own_bags < partner_bags:
            row["pair_check"] = "MISMATCH: raise this row to %s to match the %s" % (as_text(partner_bags), other_row)
        else:
            row["pair_check"] = "MISMATCH: set the %s to %s" % (other_row, as_text(own_bags))


# ---------------------------------------------------------------------------------------------------- helpers
def blank_to_none(value):
    return None if is_blank(value) else value


def first_given(override, value):
    return override if not is_blank(override) else blank_to_none(value)
