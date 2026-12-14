# Measuring soil temperature through the cold months

[Back to the README](../../README.md) · [Growing through winter](winter.md)

> **Not yet reviewed by the maintainer.** Claude gathered these sources and wrote this summary. The maintainer means
> to read the published science before defending it in public. Until then, treat each statement as a pointer to its
> source, and read the source before quoting it.

How fast a planting grows in winter depends on how cold its soil gets, and soil in a grow bag behaves differently from
soil in the ground: it warms faster on a sunny afternoon and gets colder on a still night. garden's winter model uses
estimates for one climate ([Growing through winter](winter.md), section 6). Weekly readings from your own bags and beds
are the best way to see how your garden actually behaves, and they are what a better model will be built from (#183).

## Who should measure

Anyone growing through the cold months. The readings start six weeks before the first fall frost, while the soil
cools, and run until six weeks after the last spring frost, while it warms again: soil that never frosts can still be
too cold for seed to germinate, and cold enough to vernalize the crops that need it. The margin is a setting:

```
garden config set calendar.soil_temperature_margin_weeks 8     # 0 to 26; 6 by default
```

Later, once garden records your readings (#181), the reminder may end when the soil warms back to 50–60 °F instead of
on a date; #189 researches when, how often and how deep readings help most. garden asks when you
create a garden (`garden init`: "Keep gardening through the cold months?"), and you can change the answer at any time:

```
garden config set growing.winter yes      # or no
```

With `yes`, `garden cal` adds a reminder every week of the cold season: "measure soil temperature in bags and beds".
With `no`, the reminder still appears in the weeks of that window when one of your enabled plantings is in the ground,
or goes in within six weeks (the soil it will go into, warming), and names it: a fall planting, one meant to stand
through winter, or an early spring transplant. A garden that only grows in the warm months gets no reminder. To leave the reminder out of the calendar anyway: `garden cal --no-soil-temperature` for one run, or
`garden config set calendar.soil_temperature no` for good.

## What you need

A **soil thermometer**: a dial or digital thermometer with a metal probe, 5 inches or longer, sold for gardens and
compost. A cooking thermometer with a probe works too. If you grow in several places, one thermometer moved between
them is enough.

## How to measure

- **When:** early in the morning, before the sun reaches the soil. That is near the day's low, the temperature that
  limits growth most; and readings taken at the same time of day can be compared week to week. If you can, add a
  second reading in mid-afternoon on the same day for the day's high.
- **Where:** each size of bag you have planted, and each bed. A bag in full sun and one in shade can differ by several
  degrees, so if your bags stand in different spots, measure one of each.
- **How deep:** at **seed depth, about 2 inches**, which decides germination, and in the **root zone, 4 to 6 inches**,
  where established plants grow. Push the probe straight down, wait until the reading stops changing (a minute or so
  for a dial thermometer), and read it.
- **How often:** once a week through the cold season is enough to see the pattern; more often around sowing dates.
- **Air temperature too, if you can:** the low and high from a thermometer in the shade, or from your local weather
  report. Soil warms and cools more slowly than air, and the difference between them is part of what the readings show.

## How to record

Record each reading with `garden log soil-temp 41 --depth 2 --space "5 gal bag (south wall)"` (and `garden log
air-temp 36` for the air), or keep them in a plain text file, one reading per line, in this layout (a CSV file any
spreadsheet program opens), and bring the file in with `garden log import FILE.csv` (#154): a row already imported is
skipped, so the same file can be imported again as it grows.

```
date,time,where,depth_in,temperature,unit,note
2027-11-15,07:10,5 gal bag (south wall),2,41,F,frost on the lid
2027-11-15,07:12,5 gal bag (south wall),5,44,F,
2027-11-15,07:20,bed 1,2,45,F,mulched
2027-11-15,07:21,air (shade),,36,F,
```

- **date** and **time**: when you read it (`YYYY-MM-DD`, 24-hour time).
- **where**: the bag (its size and spot) or bed, named the same way each week; `air (shade)` for an air reading.
- **depth_in**: inches below the surface (empty for air).
- **temperature** and **unit**: the reading, in `F` or `C`.
- **note**: anything that might explain it: mulch, a row cover, frost, rain, snow.

A good place for the file is your garden's own folder, `data/local/observations/soil_temperature.csv`; when your
plan is a git repository (`garden save --init-local`), `garden save` commits it with the rest of your plan.

## Why your readings matter

Plant growth through the cold months depends on day length, soil and air temperature, and each variety's own biology,
together, in ways that research describes only in part ([Growing through winter](winter.md)). garden's winter model is
a simple estimate of that, and it doesn't yet know your soil. Readings from real bags and beds are how it can learn to
do better, and how you can judge, in the meantime, how far to trust its dates for your garden
([What we know, and what we don't](../dev/principles.md#what-we-know-and-what-we-dont)).

## What happens with the readings

- **Now:** they tell you which bags and beds stay warmest, when the soil drops below the 40 °F at which cool-season
  crops all but stop growing ([Growing through winter](winter.md), section 3), and when it warms again.
- **When garden records them (#181):** the report shows them beside the winter model's assumptions.
- **Later (#183):** with readings from growers in different places, and public data where growers have none (#182),
  garden's winter slow-down can be replaced by a model that follows temperature and light day by day, and is more
  likely to predict how plants actually grow through a cold season.
