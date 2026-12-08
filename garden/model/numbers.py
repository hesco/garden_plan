"""Small numeric helpers that behave the way the workbook's spreadsheet functions do.

The plan's numbers must not change when a calculation moves from a LibreOffice formula into Python, so the few places
where Python and a spreadsheet disagree are handled here, in one place:

- ROUND in a spreadsheet rounds halves away from zero (2.5 -> 3); Python's round() rounds halves to even (2.5 -> 2).
  It also rounds what the arithmetic means, not its binary noise: 45 x 0.7 is 31.499999999999996 in floating point
  but 31.5 on paper, and ROUND gives 32. So values are read at 15 significant digits first, as LibreOffice does.
- ROUNDUP rounds away from zero.
- N() turns anything that is not a number (blank, text) into 0.
- Joining a number into text writes 3, not 3.0.
"""
import datetime
import decimal
import math


def is_number(value):
    """True for int and float values (not for bool, text or blank), like the spreadsheet's ISNUMBER."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def number_or_zero(value):
    """The value when it is a number, otherwise 0, like the spreadsheet's N()."""
    return value if is_number(value) else 0


def is_blank(value):
    return value is None or value == ""


SIGNIFICANT_DIGITS = 15                     # what a double holds reliably; past this is binary noise


def round_half_away_from_zero(value, digits=0):
    """Round like the spreadsheet's ROUND: 2.5 -> 3, -2.5 -> -3, 0.125 to 2 digits -> 0.13, and
    31.499999999999996 (45 x 0.7) -> 32, because the value is read at 15 significant digits first."""
    exact = decimal.Decimal("%.*g" % (SIGNIFICANT_DIGITS, value))
    step = decimal.Decimal(1).scaleb(-digits)
    rounded = exact.quantize(step, rounding=decimal.ROUND_HALF_UP)
    return int(rounded) if digits <= 0 else float(rounded)


def round_up(value):
    """Round to a whole number away from zero, like the spreadsheet's ROUNDUP(value; 0)."""
    whole = math.ceil(abs(value) - 1e-9)
    return whole if value >= 0 else -whole


def as_text(value):
    """How a value reads when the spreadsheet joins it into text: 3 -> "3", 2.5 -> "2.5", blank -> ""."""
    if is_blank(value):
        return ""
    if is_number(value) and float(value).is_integer():
        return str(int(value))
    return str(value)


def as_date(value):
    """A datetime.date from a date or an ISO text (YYYY-MM-DD...); None for blank."""
    if is_blank(value):
        return None
    if isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value)[:10])


def iso_week_label(day):
    """'2027-W05' for a date: the ISO year and week, as the workbook's calendar_key and iso_week columns write it."""
    year, week, _ = day.isocalendar()
    return "%d-W%02d" % (year, week)
