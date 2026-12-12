# Growing spaces: where a planting grows, and what that place is like (#98). Design note

Status: **decided** (decisions 1–8, maintainer, 2026-12-07 and 2026-12-08); no code yet. It builds on the growing-units note
(`docs/dev/growing_units.md`, #7): a planting is an `amount` in a `unit`, and it has an optional `space`. Schema v4 (#107)
adds that column, empty. This note says what a space is, how the bags you own become spaces, what the model does with
them, and the order to build it in. **Containers first**: beds and in-ground spaces follow #7's `sq_ft` and `row_ft`
units.

## The principle: a planning tool helps, it never blocks (maintainer, 2026-12-08)

This is how the whole tool is meant to work, not a rule of this design alone: .claude/CLAUDE.md rule 9 and docs/app/Usage.md's
design principles (#123). It was said while settling this note, in these words:
> "This application is a planning tool. As a user, I want to be able to test hypothesis about how I might feed myself
> four or six months from now. If I say I want to grow okra, with a `garden seed add`, then use `garden plant` to tell
> it I want a patch of two dozen plants started at two week intervals for four plantings, I want to see that harvest
> show up immediately in yield projections, even if I'm still figuring out where exactly I'm going to put them. Even
> if I never define a space in the application to host the containers, the application should still help me derive
> as much planning benefit as possible as I sort out these questions for myself. … Warn and remind, not refuse and
> frustrate."

How growing spaces follow it:
- **Spaces are optional, always.** A garden with no spaces at all plans as it does today: every enabled planting
  counts in yields, the harvest charts, hungry gaps and lean weeks (#119), and `garden shop`, from the moment you
  enable it.
- **What's missing becomes a reminder, not a gate.** No space yet: "not placed yet". No sun readings: the estimate,
  flagged. Bags of unknown fill: said so. A place too small, too shady, or without a trellis: a warning, with where
  it would do better. None of these removes a planting from the projections.
- **Every number keeps working with blanks,** and gets more precise as you fill them in.

(The okra example also needs #7 step 2's `plants` unit, "two dozen plants", so a planting can be sized in plants as
well as bags.)

## Today
- garden knows bag **sizes** (Settings: size and price per bag) and, since #88, how many bags of each size you **own**
  (`growing.bags_owned` in garden.toml, e.g. `"5:12, 7:4"`). `garden shop` subtracts owned bags from the bags to buy.
- Every bag is assumed to be in the same sunny spot. Nothing records where a bag is, whether it is filled, how deep or
  wet it is, or whether it has a trellis or a root barrier.
- A variety already says `sun_hours_needed` and `sun_fit_6hr`, and `bag_size_min_gal` / `bag_size_preferred_gal`.

## Design

### 1. The tables

| table | whose | what a row is |
|---|---|---|
| `growing_space_types` | stock **and** custom, in one table (section 1b) | a kind of space: "cloth grow bag 10 gal", "half barrel", "galvanized raised bed 4x8", "double-dug bed" … |
| `growing_supports` | stock and custom (`data/spaces/supports.csv`) | a way to hold plants up: "cattle-panel arch", "string trellis", "A-frame", "stakes", "cage" |
| `growing_shelter_types` | stock and custom (section 1c) | a kind of shelter: greenhouse, grow tunnel, cold frame, cloche, row cover, thermal mass |
| `growing_purposes` | stock and custom (section 1a) | kitchen, market, livestock, seed, soil; soil intents |
| `growing_spaces` | yours (`local/plan/spaces.csv`) | a place or container group you have, made from a type and adapted (section 1c) |
| `growing_spaces_shelter` | yours | a shelter on a space for a period (section 1c) |
| `growing_spaces_sun` | yours | your readings of a place's direct sun at the solstices and equinoxes (section 1e) |
| `provenance` (exists) | both | where each stock default came from (rule 8), as for varieties today |

**`growing_space_types`**

| column | example | note |
|---|---|---|
| `type_id` | `cloth-bag-10` | key |
| `name` | cloth grow bag, 10 gal | |
| `kind` | `container` · `raised_bed` · `in_ground` | containers first |
| `material` | fabric · polyethylene · wood · galvanized steel · ceramic · soil | |
| `volume_gal` | 10 | containers |
| `area_sq_ft` | 1.1 | footprint; beds: their area |
| `soil_depth_in` | 10 | |
| `impervious_bottom` | no | a cloth bag drains and roots can escape it into the ground; a tub does not |
| `drainage` | free · moderate · slow | |
| `holds_water` | low · medium · high | fabric dries fastest |
| `holds_heat` | low · medium · high | dark plastic and steel warm up early in spring and can cook roots in summer |
| `medium` | `soil` | `soil` · `soilless` · `hydroponic` · `aquaponic` (section 1d) |
| `plant_sites` | 36 | soilless and water media: how many plants it holds |
| `notes` | | |

Every default has a provenance row: `researched` with a source (a manufacturer's page, an extension service), or
`estimated` with why. **No numbers ship as researched until they are looked up (rule 5).** The first catalog covers
the bag sizes on your Settings (3–25 gal cloth bags), poly bags, half barrels, stiff plastic tubs, and galvanized
raised beds. A double-dug bed and a no-dig bed on hardpan come with beds.

**`growing_spaces`**

| column | example | note |
|---|---|---|
| `space_id` | `east bags` | your name for it; key |
| `type_id` | `cloth-bag-10` | what it was made from |
| `count` | 20 | identical containers in this space (1 for a bed) |
| `filled` | 6 | how many are filled with soil; blank = not known yet (garden asks, never assumes: decision 1) |
| `kind` | `container` | `place` or `container` (section 1c) |
| `within` | `south patio` | the place a container group sits in (a place may sit within a larger place) |
| `plantable` | no | places: can you plant straight into it? (an in-ground bed: yes; a patio: no) |
| `area_sq_ft` | 36 | places: floor area, or a wall's face (`surface = wall`); plantable places: the area you plant |
| `surface`, `facing` | `wall`, `S` | places: `floor` (default) or `wall`, and which way a wall faces (section 1d) |
| `water` | `hose` | places: `drip` · `hose` · `hand` · `rain only` |
| `location` | east fence | free text |
| `sun` | `full` · `part` · `shade` | places: a first estimate, used until you record readings (section 1e) |
| `moisture` | `dry` · `average` · `moist` | |
| `soil_depth_in`, `impervious_bottom` | | blank = the type's value; set = your override |
| `root_barrier` | yes | for beds; containers use `impervious_bottom` |
| `support_id` | `string-trellis` | optional, from `growing_supports` |
| `purpose` | `kitchen` | the default purpose of what grows here (section 1a); blank = `kitchen` |
| `notes` | | |

A space overrides only what differs from its type. A blank means "as the type says", so a corrected catalog value
reaches every space that didn't override it.

### 1a. What a space is for: its purpose (maintainer, 2026-12-08)
> "for larger operations, a farm family might maintain a quarter or half acre cut-and-come-again kitchen garden to
> feed the family, while working the back forty with a harvest-at-once cash crop, or feed for the livestock. … we will
> want to account for which planting beds are designated for which of these purposes, and to present those purposes
> in their own distinct graphs for easy visualization, anticipating a lean week or month."

Each space has a **purpose**, from a short shipped list that you can extend (`growing_purposes`, shared text):

| purpose | what it feeds | how its harvest is judged |
|---|---|---|
| `kitchen` | the household, through the year | steady weekly food: hungry gaps and lean weeks (#119) matter most |
| `market` | sales (a cash crop) | harvest-at-once is fine; what matters is the total, its value and timing for market |
| `livestock` | animals (feed, forage) | the animals' feed calendar: totals by month and gaps in the feed |
| `seed` | next year's seed | days to seed maturity, isolation; no food in the weekly count |
| `soil` | cover crops, green manure | no harvest; occupies the space |

**Purpose is the grower's intent, so it belongs to the planting** (maintainer, 2026-12-08, decision 6):
> "Its about the gardener / farmer intent more than the variety of seed planted."

A space has a default purpose; each **planting** has its own, which starts as its space's (or `kitchen` with no
space), so every number stays as it is today. **One purpose per planting** (maintainer, 2026-12-08: serving several
"unnecessarily complicates matters … we can always rethink this later"). The maintainer's comfrey along the tree line
is `soil`: grown mostly as a green fertilizer for the kitchen garden, its leaves going into compost tea, with only a
little dried for tea and a few plants let go to seed at a season's end.

**How a soil planting helps** is part of its purpose (`soil:` + one or more of these), because the same seed serves
different intents:

| soil intent | for example |
|---|---|
| `nitrogen` | legumes or clover in rotation after heavy feeders |
| `minerals` | comfrey and other deep-rooted plants feeding compost or compost tea |
| `drainage` | radishes (daikon) to break up heavy, compacted clay |
| `green manure` | any crop, edible or not, grown to be turned under |
| `cover` | keeping soil covered between crops |

So the purpose list stays as decided: kitchen, market, livestock, seed and soil, with intents under soil. The list
is shipped as shared text and can be extended.

**Graphs by purpose.** The Budget's harvest charts (food crops in harvest and projected pounds by week) get one chart
per purpose in use, with its own scale, so a quarter-acre kitchen garden isn't flattened by the back forty's harvest
week. Hungry gaps and lean weeks are worked out **per purpose**, against that purpose's own average week:
`garden plant gaps --purpose kitchen`, which is the default. A cash crop's harvest-at-once spike doesn't hide a lean
month in the kitchen garden. The report's Budget page shows a gap-and-lean panel per food purpose (kitchen,
livestock).

**Scale.** A kitchen garden of a quarter or half acre, and fields, need area units beyond bags: #7's `sq_ft` and
`row_ft` cover beds and rows. Fields want acres and bed-feet at farm scale, a unit to add with beds (build step 5).
Yields per area come from the variety facts, as estimates (rule 8).

### 1b. Your own space types, next to the stock ones (maintainer, 2026-12-08)
> "growing_space_types should ship with app, but I wonder if user variations on the out-of-the-box options might
> also be added to this table … As a local customization it should be stored with the garden instance … so a query
> can be made on a single table … the type_id key must be unique across both … for user_defined options, the source
> of truth must be the isolated user db, not the apps db. But any changes on the garden object's definition must be
> immediately ported to the app's db."

How that maps onto garden as it is built: **each garden has one database** (`data/local/garden.sqlite`). The program
ships no database, only text (`data/…csv`), which `garden init` and `garden data load` load into the garden's
database next to your plan. So "one table to query" is simply one table in your garden's database:

- `growing_space_types` holds both kinds of row, with an `origin` column: `stock` (shipped with garden) or
  `custom` (yours).
- **Stock rows** come from the program's text (`data/spaces/types.csv`). An upgrade refreshes them, and never
  touches a `custom` row.
- **Your rows** (`origin = custom`) are written by `garden space type add|set|remove`, in the same short transaction
  as anything else, so they are in the table the moment the command returns. Their source of truth is your garden:
  `data dump` writes them to your own plan's text (`local/plan/space_types.csv`), versioned with your plan (`garden
  save`), never to the shared catalog. A type you'd like everyone to have can be proposed for the catalog with
  `export-shared` (#71).
- **One key across both:** `type_id` is the table's primary key, so the database itself refuses a duplicate. Your
  types are prefixed `custom:` (`custom:fabric-bed-3x6`), so a later stock type can never take an id you've used.
  Code also checks, on load and on upgrade, that no stock row and custom row share an id, and stops with a message
  if they do (a type you copied in by hand, say).
- A custom type can start as a copy of a stock one: `garden space type add "custom:cloth-bag-12" --like
  cloth-bag-10 --volume 12`.

If someday there is a separate program database (a hosted garden, #103, or a shared catalog service), the same rule
holds: your garden is the source of truth for its own types, and they are copied to the shared table whenever they
change.

### 1c. Places and containers; shelter (maintainer, 2026-12-08)
> "a grow bag doesn't feed anyone unless it has a place to sit in the sun and get watered. For a container garden, we
> need not only a container and the soil which fills it. We also need a place to sit it. Both the container itself
> and the place where it sits are in fact a grow_space, and both are resources which must be managed to feed anyone.
> But accounting for both must be done so carefully to avoid over-counting a garden's capacity."

**Two kinds of growing space, one table.** `growing_spaces` gets a `kind` and a `within` column:

| kind | what it is | what it provides | examples |
|---|---|---|---|
| `place` | ground you put things on or plant into | floor area (sq ft), sun, moisture, water, shelter | the south patio, the tree line, the tunnel's footprint, a 4x8 in-ground bed |
| `container` | something that holds soil | soil volume, a footprint | 12 cloth bags of 10 gal, a half barrel, a galvanized raised bed |

A container group sits **within** a place (`within = "south patio"`). It takes the place's sun, moisture, water and
shelter, so these are recorded once, on the place, and never copied onto the bags. Moving bags under the tunnel for
winter changes their `within`, or the place gains shelter for a period (below). A place can sit within a larger
place (the tunnel within the back yard) when that helps you find things. Its conditions are its own.

**Counting capacity, without counting twice:**
- **Food comes only from what is planted into:** a filled container (unit `bag`), or a place planted directly (an
  in-ground bed: unit `sq_ft` or `row_ft`, #7). A place that only holds containers grows nothing itself. A place is
  plantable or not (`plantable`: yes for an in-ground bed, no for a patio), so its area is never added to the bags on
  it.
- **A place's area limits what can sit on it:** the footprints of the containers within it (count x the type's
  footprint) must fit its area, or `garden space list` and `doctor` flag it ("38 bags need 42 sq ft; the south patio
  has 36"). That is a check, not a source of food.
- **So a planting uses one thing:** filled bags of a container group, or area of a plantable place, never both. The
  Budget's capacity check compares bags in use with filled bags (section 3), and area in use with plantable area.
  A container's place shows only in its conditions and the fit check.

**Water** is a place's condition too: `water` = `drip` · `hose` · `hand` · `rain only`, so a place out of the hose's
reach can be seen before it is filled.

**Shelter** (greenhouse, grow tunnel, cold frame, cloche, row cover, thermal mass …) is like a support: something
attached to a space. Unlike a support, it is often there for a season only (the bags under the tunnel from November).
So it takes two tables:

| table | whose | a row is |
|---|---|---|
| `growing_shelter_types` | stock and custom (like space types, section 1b) | `greenhouse`, `grow_tunnel`, `cold_frame`, `cloche`, `row_cover`, `thermal_mass` …: how much it typically shifts the spring and fall frost dates and the coldest night it shelters plants through, each value with provenance, estimated until researched (rule 5, #7 section 3) |
| `growing_spaces_shelter` | yours | a shelter on a space for a period: `south patio`, `grow_tunnel`, 2026-11-15 to 2027-03-15 |

A shelter is put on a place (everything within it is sheltered), or on one container group (a cloche or a cold
frame over some bags). The frost-date shift applies to plantings in a sheltered space during the sheltered period.
`garden space shelter "south patio" grow_tunnel --from 2026-11-15 --to 2027-03-15`.

**"Sheltered", not "protected"** (maintainer, 2026-12-08): "Watching my grow tunnel undulate in the wind, I wonder
how much protection it provides, even if it does offer very little shelter." The word promises no more than a cover
delivers. A shelter type's frost-date shift and coldest-night figure stay estimates until researched (rule 5). A
custom shelter type can carry what you observed under your own cover (a min/max thermometer under the tunnel beats
a catalog figure), with provenance `user`.

Supports stay a column (`support_id`) for now: a trellis tends to stay put. If you move supports by season too, they
get the same pair of tables.

### 1d. Walls and hydroponics (maintainer, 2026-12-08)
> "many folks will plant on vertical walls. we should also account for hydroponic operations somehow."

**Vertical walls are places that stand up.** A place gets a `surface`: `floor` (the default) or `wall`. A wall's
`area_sq_ft` is its face (8 ft x 6 ft = 48 sq ft), and its sun depends on which way it faces, so a wall records
`facing` (S, SE, E …) as well as sun. What grows on it is containers mounted on it: pocket planters, gutters, wall
boxes, a stacked tower. They sit `within` the wall the way bags sit within a patio, and their type gives a wall
footprint instead of a floor footprint. The same counting holds: food comes from the planters, and the wall's face is
a fit check ("30 pockets need 60 sq ft; the south wall has 48"). A climbing crop on a trellis is different: it grows
from a container or bed on the floor, and the trellis is that space's support.

**Hydroponics: a container that holds water, not soil.** A space type gets a `medium`: `soil` (all of today's types),
`soilless` (coco or perlite, hand-fed), `hydroponic` (a nutrient solution: NFT channels, deep-water culture, Kratky
jars, Dutch buckets, towers) or `aquaponic` (fish feed the plants). For a soilless or water medium:
- **Capacity is plant sites, not gallons.** A 36-site NFT rail holds 36 plants, whatever their spacing in soil. It is
  #7's `plants` unit (a planting of 12 plants in a 36-site system), and the fit check counts sites in use by week.
- **Yields come from per-plant facts, not per-bag ones.** They are estimates for hydroponic culture, which can differ
  from soil, and need their own provenance (rule 8).
- **What to buy changes.** No soil. Instead: growing medium (rockwool, clay pebbles), nutrient concentrate by the
  reservoir volume and weeks in use, net pots, and the pump's power. `garden shop` prices them from the space types'
  stock values.
- **Feeding is a schedule** (EC/pH, solution changes), which is #100's subject.
- **Aquaponics also keeps fish,** which is livestock: the purpose `livestock` and its own feed. That is a later
  question for its own ticket.

Both arrive after containers (build order: walls with beds in step 5; hydroponics as its own step, ticket #122).

### 1e. Sun: your own readings, through the year (maintainer, 2026-12-08)
> "full sun means something different on the winter solstice, than it does on the summer solstice. No matter how long
> the day, the South facing wall of this house get full solar exposure from sunrise-plus-two-hours until
> sunset-less-an hour. But the yard behind (to the West of) the house gets two or four hours less sun. And the
> concrete pad that passes as a patio get even less direct sun, than that. … With four numbers for the solstices and
> equinoxes, we could interpolate solar exposure for a growing_space and use that to WARN, not refuse if a user
> proposes tomatoes for the patio that does not see full sun until 1pm or 2pm. … we must depend on our users to
> further refine what that means under local conditions."

**A table of your readings,** `growing_spaces_sun`: up to four rows per place, one for each solstice and equinox.
Each row says when the place is in direct sun, in either of two ways, whichever you observed:
- **"from sunrise + 2 h to sunset − 1 h"** (`after_sunrise_h`, `before_sunset_h`), as for the south wall. garden turns
  it into hours with that day's length, so the summer reading is longer than the winter one without your measuring
  both;
- **or hours of direct sun** (`direct_sun_h`), as you'd count them on the patio ("sun from 1 pm: 4 hours").

| space_id | point | after_sunrise_h | before_sunset_h | direct_sun_h | observed | note |
|---|---|---|---|---|---|---|
| south wall | winter solstice | 2 | 1 | | 2026-12-21 | |
| west yard | summer solstice | | | 9 | 2027-06-21 | the oak shades it after 5 pm |
| patio | spring equinox | | | 4 | 2027-03-20 | sun from 1 pm |

**Between the four points garden interpolates,** day by day, along the day length for your latitude. Day length
needs no station data: sunrise and sunset follow from latitude and date by the standard solar equations, and garden
already keeps your latitude (`site.latitude`). One reading is enough to start; each extra point refines the curve. With
none, a place falls back on its `sun` (full · part · shade) as an estimate, flagged as such.

**Readings are yours** (provenance `user`, with the date observed). A container takes its place's sun. A wall's
`facing` only suggests the first guess; your reading wins.

**What it's used for: warnings, never refusals** (decision 4). For each planting garden adds up the direct sun its
place gets over the planting's own weeks in the ground. It compares that with the variety's `sun_hours_needed`, and
warns when it falls short: "Tomato on the patio: about 4 h of direct sun a day in May–August (you observed sun from
1 pm); tomatoes want 6–8. The south wall gets 9–11 h then." It says where the sun is better instead.

### 2. The bags you own become spaces
`growing.bags_owned` moves into `growing_spaces` (decision 3 of #7): `"5:12, 7:4"` becomes two spaces, "5 gal bags"
(count 12) and "7 gal bags" (count 4), of the cloth-bag types. `sun` is `full` (what garden assumes today). **How
many are filled is asked, never assumed** (decision 1): the move asks "How many of your 12 five-gallon bags are
filled with soil?", and so do `garden init` and `garden space add`. Where nobody can be asked (the API, a
non-interactive run), `filled` stays blank: `garden shop` and `garden doctor` then say "12 five-gallon bags of unknown
fill: `garden space set "5 gal bags" filled N`" rather than pricing soil on a guess. The garden.toml key is still
read for one release and then dropped, with a message saying what replaced it. The household's weekly need
(`growing.need_lb_per_week`) moves to the database with the purposes, as a target per purpose.

### 2a. Bags carry their soil from one planting to the next (maintainer, 2026-12-08)
> "As I started putting in the cold hardy varieties, I have done so by re-purpose-ing the bags which grew cucumbers,
> okra and tomatoes in warmer months. After feeding worm casting tea to those bags periodically during the longer
> days, and letting the roots of the previous planting map channels through the soil in the bag, I simply chopped off
> the dying plants at the soil line and pressed new seed into the soil, moved them under a grow tunnel. Now those
> same grow bags host daikon, tatsoi, claytonia, kale, mustard and collards. They remain filled with soil."

What the design takes from it:
- **A filled bag stays filled across plantings.** A bag freed by a summer crop is the next crop's bag, with its soil.
  Capacity is about filled bags in use at the same time (the Budget's peak already reuses bags). New soil is bought
  only to fill bags that are empty, plus the yearly top-up. A succession in the same bag needs no new soil.
- **The soil's history is the space's.** What grew there and how it was fed (worm-casting tea, the old roots left as
  channels: chop-and-drop) belong to the space, and feed rotation (heavy feeders, then lighter ones) and soil care
  (#100). Step 3's assignment records which plantings a space held and when, so that history exists.
- **Shelter moves with the season, not with the bag.** The same bags went under a grow tunnel for winter. So
  shelter (#7 section 3's "protection": a cold frame, row cover or tunnel shifting the frost dates) is recorded **per space per
  period** ("east bags under the tunnel from 2026-11-15 to 2027-03-15"), not as a fixed property of the bag.

### 3. What changes in the plan
- **A planting's space.** `plantings.space` names a space. A blank means "any space of the planting's preferred bag
  size", which is today's behavior, so every number stays the same until you assign spaces (rule 2). `plant enable
  --space "east bags"` and `garden space assign` set it.
- **Capacity.** The Budget's "bags in use by week" (already per size) is compared with the **filled** bags of that
  size. A week that needs more than you have filled is flagged in `plant list`, on the report's Budget page and in
  `garden doctor`.
- **Shopping (`garden shop`).** First soil to fill the empty bags you own, then new bags with their soil. Empty bags
  grow no food.
- **Warnings.** `plant templates`, `plant enable` and the report warn, never refuse, when:
  - the variety's `sun_hours_needed` is more than its place gets over the planting's weeks: your readings
    (section 1e), or, without them, the `sun` estimate (full ≈ 6+ h, part ≈ 3–6, shade < 3);
  - a spreading crop (sunchoke, mint, horseradish, bamboo) goes in a space without an impervious bottom or root
    barrier, so it will escape;
  - a climbing crop (pole beans, peas, cucumbers, malabar spinach) goes in a space without a support, so it yields
    less.

  "Spreading" and "climbing" need a `habit` per variety (`bush` · `climbing` · `vining` · `spreading`). It would join
  the crop facts of #28 with provenance, so this epic adds the column rather than guessing it from names.
- **Shelter** (cold frames, row cover; #7 section 3 calls it protection) shifting frost dates hangs off a space, once its
  values are researched.
- **Density** (rows, square or hexagonal grids) is #99, and belongs to the space.

### 4. Commands and API (logic in `garden/spaces.py`, as importable functions for the GUI, #25)
```
garden space types                        # stock and custom types, with each default's provenance
garden space type add custom:ID --like TYPE [FIELD VALUE ...]   # your own type (origin = custom)
garden space type set|remove custom:ID ... # your own types only; stock ones are read-only
garden space list                         # your spaces: count, filled, sun, what is planted in them by week
garden space add NAME --type TYPE [--count N] [--filled N] --sun full|part|shade [--sun-hours H]
                 [--moisture dry|average|moist] [--location TEXT] [--depth IN] [--support SUPPORT]
garden space set NAME FIELD VALUE         # e.g. filled 12
garden space remove NAME                  # asks; refused while a planting uses it
garden space assign NAME VARIETY|PLANTING_ID
```
API (#101): `GET /spaces`, `GET /spaces/types`, `POST /spaces`, `PATCH /spaces/{space_id}`, `DELETE
/spaces/{space_id}` (with confirm), and `POST/PATCH/DELETE /spaces/types/{type_id}` for your own types. Forms in `garden serve` (#102) follow.

## Migration
One schema version, after v5 (#106); the number is whatever is next when this merges. It creates the tables of
section 1 (or those of the build step being merged: step 1 needs only the space types and your spaces), loads the
stock catalogs, and moves `growing.bags_owned` in, asking how many bags are filled (section 2). Plantings keep
`space` blank, and a blank counts as today (decision 2). **Acceptance:** with every `space` blank, the model's tables (Plantings, Weekly, Budget,
shopping) are identical before and after (rule 2).

## Build order
1. **Catalog and spaces.** Tables, the shipped types for the bag sizes on Settings (each value looked up, or marked
   estimated), `garden space types|type|list|add|set|remove`, and `bags_owned` converted. Nothing else changes yet.
2. **Filled bags in shopping.** `garden shop` buys soil for empty owned bags first.
3. **Assignment and capacity.** `plantings.space`, the per-size capacity check against filled bags, and the flags.
4. **Warnings.** Sun from the varieties' existing `sun_hours_needed`; then the `habit` column (with #28) for spreading
   and climbing.
5. **Beds,** after #7 step 2 (`sq_ft`, `row_ft`): raised and in-ground types, area capacity, root barriers, #99
   density.
6. **Purposes:** `purpose` on spaces (a default) and on plantings (one each, with soil intents), the shipped list, charts per purpose, and gaps and lean weeks per purpose
   (#119). Purposes can come earlier, right after step 1, because they work with blank spaces too (everything is
   `kitchen`). Fields and acres follow beds.

## Decisions
1. ~~Filled or empty?~~ **Decided (2026-12-08): ask, never assume.** "I own far more bags, than I have soil to fill
   them." Unknown stays unknown, and `shop`/`doctor` say so (section 2).
2. ~~Plantings not placed yet~~ **Decided (2026-12-08): (a), count them.** A planting with no space counts against
   any space that suits it (or, with no spaces defined at all, exactly as today), and shows in every projection at
   once. `plant list` marks it "not placed yet", and garden reminds you to place it as its sowing date nears. See "The
   principle" at the top.
3. ~~Sun~~ **Decided (2026-12-08):** your own readings at the solstices and equinoxes (section 1e), interpolated
   along the day length; full/part/shade only as a first estimate until you record them.
4. ~~Warnings only~~ **Decided (2026-12-08): warn, never refuse.**
5. ~~Name~~ **Decided (2026-12-08): `garden space`.**
6. ~~Purposes~~ **Decided (2026-12-08):** kitchen, market, livestock, seed, soil. Purpose is the grower's intent: on
   the planting (defaulting from its space), **one purpose per planting** for now, with soil intents (nitrogen,
   minerals, drainage, green manure, cover).
7. ~~Lean line~~ **Decided (2026-12-08):** by default a share of the average week, averaged over the weeks that
   produce (a hobby garden may not be feeding anyone). When the grower says what they need (`garden init`, e.g. 15
   lb a week for a household), any week below the need is a lean, hunger-gap week: a 14 lb week is short. garden then
   prompts ahead, because preventing a shortfall usually means sowing two to four months before it. Per purpose
   once purposes exist (`kitchen` first; a livestock ration later). The whole-plan version is in #120.
8. ~~Places and containers~~ **Decided (2026-12-08):** one table with `kind` and `within`; food only from what is
   planted into; a place's area (floor or wall face) is a fit check. Shelter, not protection. Walls and hydroponics:
   section 1d.
