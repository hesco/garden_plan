# Growing through winter: why plants slow down, and how garden models it

[Back to the README](../../README.md)

> **Not yet reviewed by the maintainer.** Claude gathered these sources and wrote this summary. The maintainer means
> to read the published science before defending it in public. Until then, treat each statement as a pointer to its
> source, and read the source before quoting it.

Seed packets give "days to maturity" for a crop sown into warm soil in long days. A planting that grows through late
fall and winter takes longer, sometimes much longer, and garden stretches its harvest dates to account for that. This
page explains why plants slow down in winter, what the research says about it, how garden approximates it today, and
how that is meant to improve.

Two things slow a plant in winter, and they overlap: **less light** and **colder soil and air**. Which one dominates
depends on where the garden is.

## 1. Day length

How long the sun is up depends only on the date and the latitude: it is astronomy, and it can be calculated exactly
for any garden. garden uses the model published by Forsythe and colleagues in 1995, which agrees with the published
astronomical tables to within a minute between 40° North and South, and to within 7 minutes at 60°.[^1] It counts
the day from sunrise to sunset as published sunrise and sunset times do: the top edge of the sun at the horizon,
allowing for the bending of light by the atmosphere. How sunrise is defined matters: the authors found that the choice
alone can shift the hours of daylight summed over a growing season by up to a week.[^1]

The report's Settings page charts day length across the plan for the garden's latitude (#170). Some examples:

| Latitude | Shortest day | Longest day | Days under 10 hours |
|---|---|---|---|
| 30° N (the Gulf Coast) | 10 h 13 m | 14 h 05 m | none |
| 34° N | 9 h 53 m | 14 h 25 m | about Dec 6 to Jan 7 |
| 40° N | 9 h 19 m | 15 h 01 m | about Nov 16 to Jan 28 |
| 45° N | 8 h 46 m | 15 h 37 m | about Nov 6 to Feb 6 |

**The 10-hour rule.** Growers who harvest through winter use a rule of thumb from the Maine farmer Eliot Coleman: the
"Persephone period", the stretch of the year when days are shorter than 10 hours, during which most crops barely
grow.[^2] It is a practitioner's observation rather than a laboratory threshold, but it describes real farms well. At
Johnny's Selected Seeds' research farm in Albion, Maine (about 44.5° N), the period is reported to run from November 6
to February 6,[^3] which is what the day-length model gives for 45° N. Growers plan around it: fall crops are sown so
they are near full size before the period begins, because through it a garden holds its harvest more than it grows
it.[^2][^3]

## 2. Light: the daily light integral

Day length is only part of the light a plant receives. What drives growth is the total light the plant can use for
photosynthesis over a whole day, the **daily light integral** (DLI), measured in moles of light per square meter per
day.[^4] It combines how long the day is with how strong the light is, and the light is weak in winter: the sun is low,
and clouds are more frequent in many places. So a 10-hour day in December delivers much less light than a 10-hour day
in March or September.

Extension research on greenhouse crops gives a sense of scale. Leafy greens such as lettuce do well at 15 to 20
mol/m²/day, tomatoes and strawberries need more than 20,[^5] and vegetable transplants manage on 10 to 12.[^6] Inside an
Indiana greenhouse in winter, sunlight supplies only about 5, and lettuce grown in light that low grows slowly, takes
longer to harvest and stretches.[^5] Outdoors there is more light than under glass, but the seasonal swing is the same,
and maps of outdoor DLI by month across the United States show how much it drops in winter.[^7]

The 10-hour rule is best read as a convenient marker for "the light has fallen too low": growth tapers as the light
falls, rather than switching off at exactly 10 hours.

## 3. Temperature: growing degree days

Warmth sets how fast a plant develops. Agronomists measure it in **growing degree days** (GDD): each day adds the
amount by which its average temperature exceeds a base temperature below which the crop doesn't develop.[^8][^9] A base of
40 °F (about 5 °C) is common for cool-season crops such as peas, lettuce and the cabbage family, and 50 °F (10 °C) for
warm-season crops such as sweet corn;[^9] above about 86 °F (30 °C) many crops develop no faster.[^9] Degree-day models
predict harvest dates more accurately than the calendar days printed in seed catalogs,[^8] which is why seed companies
and extension services use them.

In winter, cool-season crops collect few degree days: a week of days averaging 42 °F adds only a few, and colder weeks
add none.

## 4. Soil temperature and germination

Seeds germinate at a pace set by soil temperature, and the classic measurements were made by J. F. Harrington at the
University of California, Davis, in the 1950s: for each vegetable, the number of days for seedlings to appear at soil
temperatures from 32 °F to 104 °F.[^10] Tomato seed, for example, comes up in about a week at its best temperatures, but
takes more than forty days at 50 °F.[^10] Soil warms and cools more slowly than air, and soil in a grow bag swings more
than soil in the ground: warmer on a sunny afternoon, colder on a still night.

## 5. Light and temperature together

Both limits act at once, and how they combine is still studied. Plant scientists have tried multiplying degree days by
day length ("photothermal" time), and adding a day-length term to temperature models. The evidence is mixed:

- A 1995 study of 130 plant species at eight sites in central North America (39° to 50° N) found that neither degree
  days nor degree days times day length could predict the flowering of both early- and late-flowering species across
  that range of latitude.[^11]
- In fruit-tree studies, adding a day-length term to a temperature model improved predictions of when apple and sour
  cherry trees blossom.[^12][^13]

So the direction is clear, light and warmth both count, but no single formula is established for vegetables grown
through winter.

**Where each limit dominates.** Far north, short days come first: at 45° N days are under 10 hours for three months. In
the mid-South it is the other way round. At about 34° N days dip below 10 hours for only a month, and barely: the
shortest is 9 h 53 m. Yet growth there still slows for longer, from late November through January, because the soil in
bags sits in the 30s and 40s °F, at or below the base temperature of cool-season crops, and because the low winter sun
gives little light even on 10-hour days. Cold lags light, too: the shortest day is December 21, but the coldest air comes
in January, and soil lags behind the air.

## 6. How garden models it today

garden's planting dates account for winter in two ways, both shown on the report's Settings page and editable there:

- **The winter slow-down.** Between two dates each winter (`winter1_stall_start` and `winter1_stall_end`, and the same
  for the next winter), a planting is assumed to grow at a fraction of its normal pace: `winter_growth_factor`, 30 %
  by default. The extra time is added to its harvest dates.
- **Slow germination in cold soil.** Each month has a multiplier on the seed's days to germinate (2.5 in January:
  two and a half times as long), a coarse stand-in for Harrington's table.

The default dates, November 22 to February 1, and the multipliers were set for a garden at about 34° N in zone 8b.
They reflect cold as well as short days there, which is why that window is wider than the days under 10 hours. For a
garden elsewhere they are estimates, and labeled as such. Moving the window with the garden's own latitude is planned
(#169).

These are deliberately simple approximations. They capture the size of the effect in one climate; they don't respond to
a particular winter, a particular spot, or the difference between a bag and a bed.

**What this model does not do.** The slow-down window is a pair of dates, not day length itself, and it stands in for
cold as well as short days: it does not separate the two, though they act on plants in different ways (sections 1 to
5). It knows nothing of a variety's own biology beyond its days to maturity: a frost-hardy kale and a tender lettuce
slow down alike. The research above describes each factor in part; how they combine in a given plant, in a given
winter, is not well enough understood for garden to predict it, and the docs should not pretend otherwise. garden aims
to apply the best research to each factor as its models grow ([What we know, and what we don't](../dev/principles.md#what-we-know-and-what-we-dont));
until then, treat its winter dates as a first estimate, and a grower's own records as the better guide.

## 7. Making it better

A better model would follow each planting day by day: degree days above the crop's own base temperature, scaled by that
day's light, with germination from soil temperature by crop. That needs two kinds of data that garden doesn't have yet:

- **Growers' own readings.** Soil temperature in bags and beds through the cold months is the most useful thing a
  grower can record. [Measuring soil temperature](soil_temp.md) describes how (#180); garden will take the readings in
  (#181).
- **Public data.** Weather-station normals, soil-temperature networks and solar radiation records may fill in where
  growers have no readings; which sources are usable is being researched (#182).

With both, the winter slow-down can be replaced by a model that is more likely to predict how plants actually grow
through a cold season (#183). Until then, the current model is a reasonable first approximation, and a grower's own
observations are the best check on it.

## Notes

[^1]: Forsythe, W. C., Rykiel, E. J., Stahl, R. S., Wu, H.-i., and Schoolfield, R. M. (1995). A model comparison for
    daylength as a function of latitude and day of year. *Ecological Modelling* 80(1): 87–95.
    <https://doi.org/10.1016/0304-3800(94)00034-F>. garden's code: `garden/model/daylight.py`.

[^2]: Coleman, E. (2009). *The Winter Harvest Handbook*. Chelsea Green. Discussed by the UC Master Gardener Program of
    Contra Costa, "The Period of Persephone": <https://ucanr.edu/node/115929>; and by Cornell Small Farms, "Easy Ways to
    Harvest More this Fall": <https://smallfarms.cornell.edu/2020/10/easy-ways-to-harvest-more-this-fall/>.

[^3]: Johnny's Selected Seeds, *Winter Growing Guide: High Tunnel Scheduling*:
    <https://www.johnnyseeds.com/growers-library/methods-tools-supplies/winter-growing-season-extension/winter-growing-guide-high-tunnel-scheduling.html>.

[^4]: Torres, A. P., and Lopez, R. G. (2010). *Measuring Daily Light Integral in a Greenhouse*. Purdue Extension
    HO-238-W. <https://www.extension.purdue.edu/extmedia/ho/ho-238-w.pdf>.

[^5]: Nemali, K. (2018). *Greenhouse and Indoor Production of Horticultural Crops: Determining the Economic Value of
    Providing Supplemental Light to Lettuce During Winter Production*. Purdue Extension HO-283-W, a free download
    from the Purdue Extension Education Store: <https://edustore.purdue.edu/ho-283-w.html>. The same figures, on the
    web: Nemali, K., and Langenhoven, P., *How to determine if supplemental lighting is economical for hydroponic
    lettuce production in winter?*
    <https://www.purdue.edu/hla/sites/cea/article/how-do-i-know-if-supplemental-lighting-is-economical-for-hydroponic-lettuce-in-winter/>.

[^6]: Maynard, E. (2019). *Seasonal Daily Light Integrals Across Indiana*. Purdue Extension HO-303-W, a free
    download from the Purdue Extension Education Store: <https://edustore.purdue.edu/ho-303-w.html>.

[^7]: Korczynski, P. C., Logan, J., and Faust, J. E. (2002). Mapping monthly distribution of daily light integrals across
    the contiguous United States. *HortTechnology* 12(1): 12–16. Its maps are reproduced in Torres and Lopez (note 4).

[^8]: Andrews, N., Coop, L., Stoven, H., Noordijk, H., and Heinrich, A. (2021). *Vegetable Degree-Day Models: An
    Introduction for Farmers and Gardeners*. Oregon State University Extension EM 9305.
    <https://extension.oregonstate.edu/catalog/em-9305-vegetable-degree-day-models-introduction-farmers-gardeners>.

[^9]: Purdue Extension, "Understanding Growing Degree Days" (2025):
    <https://www.extension.purdue.edu/news/county/whitley/2025/08/understanding-growing-degree-days.html>; and Michigan
    State University Extension, "Understanding growing degree-days":
    <https://www.canr.msu.edu/news/understanding_growing_degree_days>.

[^10]: Harrington, J. F. (1954). *Soil temperature conditions for vegetable seed germination*. Department of Vegetable
    Crops, University of California, Davis, Agricultural Extension leaflet. Reproduced by the UC Master Gardener
    Program: <https://ucanr.edu/program/uc-master-gardener-program/seed-germination-temperature-and-timing>; and by
    Oregon State University Extension:
    <https://extension.oregonstate.edu/gardening/soil-compost/soil-temperature-conditions-vegetable-seed-germination>.

[^11]: White, L. M. (1995). Predicting flowering of 130 plants at 8 locations with temperature and daylength. *Journal
    of Range Management* 48(2): 108–114. doi:10.2307/4002795. Free full text in the University of Arizona's
    archive of the journal: <https://hdl.handle.net/10150/644447>; the Society for Range Management's record:
    <https://rangelandsgateway.org/dlio/20548>.

[^12]: Blümel, K., and Chmielewski, F.-M. (2012). Shortcomings of classical phenological forcing models and a way to
    overcome them. *Agricultural and Forest Meteorology* 164: 10–19.

[^13]: Matzneller, P., Blümel, K., and Chmielewski, F.-M. (2014). Models for the beginning of sour cherry blossom.
    *International Journal of Biometeorology* 58(5): 703–715.
