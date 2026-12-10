"""Day length from latitude: how many hours the sun is up on a given date (#169).

Day length shapes what a garden can do in a season: growth all but stops when days get short in winter, lettuce and
spinach bolt as days lengthen, and onions bulb at a day length that depends on the variety. It is pure astronomy: the
latitude and the date fix it, so it needs no table and no network.

The formula is the CBM model (Forsythe, Rykiel, Stahl, Wu and Schoolfield, "A model comparison for daylength as a
function of latitude and day of year", Ecological Modelling 80, 1995): the sun's declination from the day of the year,
then the hour angle at which the top of the sun's disc meets the horizon, allowing for refraction (0.8333 degrees, the
same convention as published sunrise and sunset times). It agrees with them to within a few minutes.
"""
import datetime
import math

SUNRISE_ANGLE_DEGREES = 0.8333      # the top of the sun's disc at the horizon, plus atmospheric refraction
SHORT_DAY_HOURS = 10                # below this most vegetables all but stop growing (Coleman's "Persephone period")


def day_length_hours(latitude, day):
    """Hours from sunrise to sunset at this latitude (degrees north; south is negative) on this date."""
    declination = solar_declination(day.timetuple().tm_yday)
    latitude_radians = math.radians(latitude)

    cosine_of_hour_angle = ((math.sin(math.radians(SUNRISE_ANGLE_DEGREES))
                             + math.sin(latitude_radians) * math.sin(declination))
                            / (math.cos(latitude_radians) * math.cos(declination)))
    cosine_of_hour_angle = min(1.0, max(-1.0, cosine_of_hour_angle))       # polar day (-1) or polar night (1)

    return 24 - (24 / math.pi) * math.acos(cosine_of_hour_angle)


def solar_declination(day_of_year):
    """The sun's declination in radians on this day of the year (the CBM model's revolution angle, then declination)."""
    revolution_angle = 0.2163108 + 2 * math.atan(0.9671396 * math.tan(0.00860 * (day_of_year - 186)))
    return math.asin(0.39795 * math.cos(revolution_angle))


def day_lengths(latitude, first_day, last_day):
    """[(date, hours)] for every day from first_day to last_day, inclusive."""
    days = []
    day = first_day
    while day <= last_day:
        days.append((day, day_length_hours(latitude, day)))
        day += datetime.timedelta(days=1)
    return days


def hours_and_minutes(hours):
    """9.91 -> "9 h 55 m": how day length is usually printed."""
    whole_minutes = int(round(hours * 60))
    return "%d h %02d m" % (whole_minutes // 60, whole_minutes % 60)
