"""How many plants a planting's amount stands for, by its unit (#7).

A planting's size is an amount in a unit (the amount is the bags_to_plant column until the open PRs are merged and it
is renamed amount):

    bag      amount x plants_per_bag            the variety's plants per bag of its preferred size, as before #7
    sq_ft    amount x 144 / spacing_in^2         a square grid at the in-row spacing, until #99 adds density strategies
    row_ft   amount x 12 / spacing_in            one row at the in-row spacing
    plants   amount                              crowns, slips, cuttings, anything counted by the plant

A blank unit is a bag, so gardens from before #7 calculate exactly as they did. Only bags hold soil and count as
bags in use on the Budget; beds and rows are described by growing spaces later (#98).
"""
from .numbers import number_or_zero

BAG = "bag"
SQUARE_FEET = "sq_ft"
ROW_FEET = "row_ft"
PLANTS = "plants"
SQUARE_INCHES_PER_SQUARE_FOOT = 144
INCHES_PER_FOOT = 12


def unit_of(planting):
    """The planting's unit; blank (a garden from before #7, or a workbook without the column) is a bag."""
    return planting.get("unit") or BAG


def is_in_bags(planting):
    return unit_of(planting) == BAG


def amount_of(planting):
    return number_or_zero(planting["bags_to_plant"])


def plants_in(planting, calculated):
    """The number of plants the planting's amount stands for (not rounded: quantities round after the seed overage).

    For bags this is plants_per_bag x amount, computed in that order so that a bag garden's numbers are exactly
    what they were before #7. A bed or row whose variety has no spacing gives 0, and `garden data check` says so."""
    unit = unit_of(planting)
    amount = amount_of(planting)

    if unit == BAG:
        return number_or_zero(calculated["plants_per_bag"]) * amount
    if unit == PLANTS:
        return amount

    spacing = number_or_zero(calculated.get("spacing_in"))
    if spacing <= 0:
        return 0
    if unit == SQUARE_FEET:
        return amount * SQUARE_INCHES_PER_SQUARE_FOOT / (spacing * spacing)
    if unit == ROW_FEET:
        return amount * INCHES_PER_FOOT / spacing
    return 0
