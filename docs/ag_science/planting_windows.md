# When to plant: dates counted from your frost dates, not zone profiles (#41)

[Back to the growing science](README.md)

> **Not yet reviewed by the maintainer.** Claude gathered these sources and wrote this summary. The maintainer means
> to read the published science before defending it in public. Until then, treat each statement as a pointer to its
> source, and read the source before quoting it.

garden times each planting from the garden's own **last spring frost** and **first fall frost**. It doesn't use the
hardiness zone. This page explains why, with the published guidance it follows. It then walks through the code that
does it, and lists what it doesn't do yet. It is the background for #41's Question 1: do the planting templates need
one set of offsets per zone band?

## 1. What extension services tell gardeners

US extension services publish vegetable planting dates as **weeks before or after the average last spring frost**,
by how much cold a crop tolerates:

- **Purdue** groups crops this way:[^1]
  - hardy crops, which tolerate a hard frost: plant 4 to 6 weeks before the last spring frost;
  - semi-hardy crops, which tolerate a light frost: 2 to 4 weeks before;
  - warm-season crops: after it.
- **Utah State** uses the same four groups, A to D:[^2]
  - hardy, as soon as the soil can be worked, usually 45 to 60 days before the average last frost;
  - semi-hardy, a week or two later;
  - tender, on the average last-frost date;
  - very tender, at least a week after it.
- **UNH** gives each crop its weeks from seed to transplant, and when it's safe to set out against the last frost:
  kale 4 weeks before, basil 2 weeks after.[^3]

**For fall, they count back from the first fall frost.**
- **The formula:**
  - the crop's days to maturity;
  - plus the length of its harvest;
  - plus a **"fall factor"** of about 14 days for the slower growth of cooler, shorter days;
  - plus another 14 days for frost-tender crops, which must mature before the first frost.
  - Virginia Tech[^4] and Nebraska[^5] both publish this. Maryland calls the 14 days a "short-day factor".[^6]
- **Purdue** gives the same method: start from the average first frost date, and count back the days to maturity.[^7]

**Location enters through the frost dates.** The same rule ("4 weeks before last frost") gives early March in a mild
garden and mid-May in a cold one. Utah State's own table shows it. Ogden (average last frost May 3) sows the hardy
group from March 15. Beaver (June 6) waits until April 15.[^2]

## 2. Frost dates are probabilities

A frost date is not a fixed day. It's the day before (spring) or after (fall) which a freeze has happened in a given
share of past years.
- **NOAA's 1991–2020 US Climate Normals** publish these dates for each weather station at probability levels from 10 %
  to 90 %, for 36 °F, 32 °F and 28 °F.[^8][^9]
- **How much they move:** Purdue notes that the first fall frost has a 10 % chance by its date. About two weeks later
  the chance is 50 %.[^7]

garden looks up the nearest station's normals for the garden's postal code (`garden/site.py`, from #8). It uses the
probability in `site.frost_probability`:
- 30 % by default;
- 50 for the median date;
- 10 for the most cautious, in a garden that can't risk a late frost.

## 3. Why not the hardiness zone

The USDA Plant Hardiness Zone Map is built from one number: **the average annual extreme minimum winter
temperature**. It shows it in 10 °F zones and 5 °F half-zones.[^10][^11]

- **What it's for:** USDA presents it as a general guide for growing **perennial** plants.[^10] Its authors describe its
  purpose as predicting which plants survive the winter.[^12]
- **What it leaves out:** the same paper quotes Skinner (1962), who counted three separate factors in where plants can
  grow: "frost dates, length of the growing season, and minimum winter temperatures".[^12] Two places with the same
  winter low can have very different springs and falls. Coast and inland, or a valley and the hill above it, are
  examples.

So the zone is the right measure for whether a perennial survives the winter. In garden that's the variety's
`cold_hardy_to_F` and whether perennials overwinter (see the design note
[garden location](../dev/garden_location.md)). It's the wrong measure for when to sow an annual. Timing by zone bands
would repeat what the frost dates already give, more coarsely, and could disagree with them inside one band.

## 4. How garden does it, in the code

**The planting templates**, `data/templates/planting_templates.csv`, are rows of "do this, so many days from that
anchor":

- **Each row's anchor:**
  - `LSF27`, the last spring frost of 2027: 86 rows;
  - `FFF27`, the first fall frost of 2027: 67 rows;
  - `LSF28`: 5 rows;
  - `NOW26`, the plan's start: 18 rows.
- **The offsets:** spring rows run from 49 days before the last frost to 133 days after it. Fall rows run from 90 to 4
  days before the first frost.
- **The anchors move with the garden.** `garden init` and `garden config zone` look up the postal code's frost dates
  (`garden/site.py`), and write them to `garden.toml`'s `[site]`. `garden/model/inputs.py` turns them into the anchor
  dates on Settings (`anchor_dates`). Change them, and `reanchor` moves every planting with them (#40).

**One planting's dates**, in `garden/model/plantings.py`:

1. **The action date** (`action_dates`): the anchor date plus `offset_days`. Seed started indoors begins
   `indoor_lead_days` earlier, so the transplant lands on the anchor date plus the offset. A date you record
   (`planted_date_actual`) replaces the computed one.
2. **Emergence** (`cold_soil_extra_days`): `days_to_germinate` assumes warm soil. Each month on Settings has a
   multiplier: 2.5 in January (two and a half times as long), 1 from May to September. It's a coarse stand-in for the
   soil-temperature tables in [Growing through winter](winter.md#4-soil-temperature-and-germination).
3. **The first harvest** (`growing_dates`): growth starts after emergence. The first harvest is `days_to_harvest`
   later, plus a winter delay.
4. **The winter delay** (`winter_growth_delay_days`): between two dates each winter (Settings rows 30 to 33, November
   22 to February 1 by default), a planting grows at `winter_growth_factor` of its normal pace, 30 %. The delay is the
   growing time that falls in that window, stretched by the slow pace.

   This is the extension services' "fall factor" made specific to each planting.
   - **The extension rule** adds 14 days to every fall crop.
   - **garden's delay** depends on how much of a planting's growth falls in the slow window. A crop that matures in
     October loses nothing; one growing through December loses weeks.
   - **Why it slows down:** day length below about 10 hours, light, and cold soil. The research is in
     [Growing through winter](winter.md).
5. **The end of the harvest**: the first harvest plus `harvest_window_days`.

## 5. What it doesn't do yet

**No check against the length of the season.**
- **The gap:** nothing compares a window's days to maturity and harvest with the garden's frost-free days. In a short
  season, a fall window counted from the first frost can start before the spring window's crop is out of the bag. A
  slow crop can also be offered too late to ripen.
- **What it could use:** NOAA publishes growing-season length at the same probability levels as the frost dates.[^9]
- **Status:** a check like that is a planned warning (rule 9: warn, don't refuse). It isn't built yet.

**The winter window doesn't move with the garden yet.** Its dates were set for one garden at about 33.5° N. A garden
farther north has a longer stretch of short days. How to move it with latitude, and with frost dates, is an open
choice on the roadmap.

**The fall offsets are fixed numbers of days.**
- **What they assume:** the extension formula adds each crop's days to maturity. garden's templates carry an offset
  already chosen for the crop's usual days to maturity.
- **When that's a problem:** a variety much slower than its template's would need a larger offset.
- **What garden does now:** the winter delay above catches some of it, by pushing the harvest later. It doesn't move
  the sowing date earlier.

**What this means for #41 Question 1.** The evidence supports option (b). The offsets stay relative to each garden's
own frost dates, which is how extension services publish them, and which already move with location. Where location
needs more than that is:
- the season-length warning;
- a winter window that moves with latitude;
- germination from soil temperature, with growers' own readings (#180, #181, #183).

That's work on the frost dates and the winter model, not one set of offsets per zone band.

## Notes

[^1]: Purdue Extension, *Vegetable Planting Calendar* (HO-186-W).
    https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-186-w.html
[^2]: Utah State University Extension, *Suggested Vegetable Planting Dates for Utah*.
    https://extension.usu.edu/yardandgarden/research/suggested-vegetable-planting-dates-for-utah.php ; and *Ask an
    Expert: Spring 2025 Planting Guide*, https://www.usu.edu/today/story/ask-an-expert-spring-2025-planting-guide
[^3]: University of New Hampshire Extension, *Growing Vegetables: When to Plant Your Vegetable Garden*.
    https://extension.unh.edu/resource/growing-vegetables-when-plant-your-vegetable-garden-fact-sheet
[^4]: Virginia Cooperative Extension, *Fall Vegetable Gardening* (426-334), revised March 2026.
    https://pubs.ext.vt.edu/426/426-334.html
[^5]: Nebraska Extension, *Fall Vegetable Gardening* (G1343). https://extensionpubs.unl.edu/publication/g1343/2006/html/view
[^6]: University of Maryland Extension, *Fall Vegetable Gardening and Season Extension*.
    https://extension.umd.edu/resource/fall-vegetable-gardening-and-season-extension
[^7]: Purdue Extension, *The Fall Vegetable Garden* (HO-66-W).
    https://ag.purdue.edu/department/hla/extension/extension-publications-library/ext-pubs/ho-66-w.html
[^8]: NC State Extension, *Interpreting Freeze/Frost Probabilities from the National Centers for Environmental
    Information*. https://content.ces.ncsu.edu/interpreting-freezefrost-probabilities-from-the-national-centers-for-environmental-information
[^9]: American Public Gardens Association, *Frost/Freeze Data* (on NOAA's frost/freeze and growing-season Normals).
    https://www.publicgardens.org/resource/frostfreeze-data/ ; NOAA NCEI, *Last spring freeze*,
    https://www.ncei.noaa.gov/news/last-spring-freeze
[^10]: USDA ARS, *USDA Plant Hardiness Zone Map*: about the map. https://planthardiness.ars.usda.gov/node/13
[^11]: USDA ARS, *USDA Unveils Updated Plant Hardiness Zone Map* (2023).
    https://www.ars.usda.gov/news-events/news/research-news/2023/usda-unveils-updated-plant-hardiness-zone-map/
[^12]: Widrlechner, M. P., Daly, C., Keller, M., and Kaplan, K. (2012). Horticultural Applications of a Newly Revised
    USDA Plant Hardiness Zone Map. *HortTechnology* 22(1): 6–19.
    https://journals.ashs.org/view/journals/horttech/22/1/article-p6.xml
