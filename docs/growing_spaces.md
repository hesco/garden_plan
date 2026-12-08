# Growing spaces: where a planting grows, and what that place is like (#98). Design note

Status: **proposal, for the maintainer's decision.** No code yet. It builds on the growing-units note
(`docs/growing_units.md`, #7): a planting is an `amount` in a `unit`, and it has an optional `space`. Schema v4 (#107)
adds that column, empty. This note says what a space is, how the bags you own become spaces, what the model does with
them, and the order to build it in. **Containers first**: beds and in-ground spaces follow #7's `sq_ft` and `row_ft`
units.

## Today
- garden knows bag **sizes** (Settings: size and price per bag) and, since #88, how many bags of each size you **own**
  (`growing.bags_owned` in garden.toml, e.g. `"5:12, 7:4"`). `garden shop` subtracts owned bags from the bags to buy.
- Every bag is assumed to be in the same sunny spot. Nothing records where a bag is, whether it is filled, how deep or
  wet it is, or whether it has a trellis or a root barrier.
- A variety already says `sun_hours_needed` and `sun_fit_6hr`, and `bag_size_min_gal` / `bag_size_preferred_gal`.

## Proposal

### 1. Three catalogues and one table of your own

| table | whose | what a row is |
|---|---|---|
| `growing_space_types` | shipped, extendable (shared text, `data/spaces/types.csv`) | a kind of space: "cloth grow bag 10 gal", "half barrel", "galvanized raised bed 4x8", "double-dug bed" … |
| `growing_supports` | shipped, extendable (`data/spaces/supports.csv`) | a way to hold plants up: "cattle-panel arch", "string trellis", "A-frame", "stakes", "cage" |
| `growing_spaces` | yours (`local/plan/spaces.csv`) | a space you have, made from a type and adapted |
| `provenance` (exists) | both | where each shipped default came from (rule 8), as for varieties today |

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
| `notes` | | |

Every default has a provenance row: `researched` with a source (a manufacturer's page, an extension service), or
`estimated` with why. **No numbers ship as researched until they are looked up (rule 5).** The first catalogue covers
the bag sizes on your Settings (3–25 gal cloth bags), poly bags, half barrels, stiff plastic tubs, and galvanized
raised beds. A double-dug bed and a no-dig bed on hardpan come with beds.

**`growing_spaces`**

| column | example | note |
|---|---|---|
| `space_id` | `east bags` | your name for it; key |
| `type_id` | `cloth-bag-10` | what it was made from |
| `count` | 20 | identical containers in this space (1 for a bed) |
| `filled` | 6 | how many are filled with soil and ready to plant |
| `location` | east fence | free text |
| `sun` | `full` · `part` · `shade` | required |
| `sun_hours` | 7 | optional, more precise; warnings use it when given |
| `moisture` | `dry` · `average` · `moist` | |
| `soil_depth_in`, `impervious_bottom` | | blank = the type's value; set = your override |
| `root_barrier` | yes | for beds; containers use `impervious_bottom` |
| `support_id` | `string-trellis` | optional, from `growing_supports` |
| `purpose` | `kitchen` | the default purpose of what grows here (section 1a); blank = `kitchen` |
| `notes` | | |

A space overrides only what differs from its type. A blank means "as the type says", so a corrected catalogue value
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

### 2. The bags you own become spaces
`growing.bags_owned` moves into `growing_spaces` (decision 3 of #7): `"5:12, 7:4"` becomes two spaces, "5 gal bags"
(count 12) and "7 gal bags" (count 4), of the cloth-bag types. `sun` is `full` (what garden assumes today), and
`filled` follows decision 1 below. The garden.toml key is still read for one release and then dropped, with a message
saying what replaced it.

### 3. What changes in the plan
- **A planting's space.** `plantings.space` names a space. A blank means "any space of the planting's preferred bag
  size", which is today's behaviour, so every number stays the same until you assign spaces (rule 2). `plant enable
  --space "east bags"` and `garden spaces assign` set it.
- **Capacity.** The Budget's "bags in use by week" (already per size) is compared with the **filled** bags of that
  size. A week that needs more than you have filled is flagged in `plant list`, on the report's Budget page and in
  `garden doctor`.
- **Shopping (`garden shop`).** First soil to fill the empty bags you own, then new bags with their soil. Empty bags
  grow no food.
- **Warnings.** `plant templates`, `plant enable` and the report warn, never refuse, when:
  - the variety's `sun_hours_needed` is more than the space's `sun_hours` (or `sun`: full ≈ 6+, part ≈ 3–6, shade < 3,
    an estimate to be researched);
  - a spreading crop (sunchoke, mint, horseradish, bamboo) goes in a space without an impervious bottom or root
    barrier, so it will escape;
  - a climbing crop (pole beans, peas, cucumbers, malabar spinach) goes in a space without a support, so it yields
    less.

  "Spreading" and "climbing" need a `habit` per variety (`bush` · `climbing` · `vining` · `spreading`). It would join
  the crop facts of #28 with provenance, so this epic adds the column rather than guessing it from names.
- **Protection** (cold frames, row cover) shifting frost dates is #7's section 3. It hangs off a space too, once its
  values are researched.
- **Density** (rows, square or hexagonal grids) is #99, and belongs to the space.

### 4. Commands and API (logic in `garden/spaces.py`, as importable functions for the GUI, #25)
```
garden spaces types                       # the catalogue, with each default's provenance
garden spaces list                        # your spaces: count, filled, sun, what is planted in them by week
garden spaces add NAME --type TYPE [--count N] [--filled N] --sun full|part|shade [--sun-hours H]
                  [--moisture dry|average|moist] [--location TEXT] [--depth IN] [--support SUPPORT]
garden spaces set NAME FIELD VALUE        # e.g. filled 12
garden spaces remove NAME                 # asks; refused while a planting uses it
garden spaces assign NAME VARIETY|PLANTING_ID
```
API (#101): `GET /spaces`, `GET /spaces/types`, `POST /spaces`, `PATCH /spaces/{space_id}`, `DELETE
/spaces/{space_id}` (with confirm). Forms in `garden serve` (#102) follow.

## Migration
One schema version, after v5 (#106); the number is whatever is next when this merges. It creates the four tables
(three catalogues and yours), loads the shipped catalogues, and converts `growing.bags_owned` as in section 2.
Plantings keep `space` blank. **Acceptance:** with every `space` blank, the model's tables (Plantings, Weekly, Budget,
shopping) are identical before and after (rule 2).

## Build order
1. **Catalogue and spaces.** Tables, the shipped types for the bag sizes on Settings (each value looked up, or marked
   estimated), `garden spaces types|list|add|set|remove`, and `bags_owned` converted. Nothing else changes yet.
2. **Filled bags in shopping.** `garden shop` buys soil for empty owned bags first.
3. **Assignment and capacity.** `plantings.space`, the per-size capacity check against filled bags, and the flags.
4. **Warnings.** Sun from the varieties' existing `sun_hours_needed`; then the `habit` column (with #28) for spreading
   and climbing.
5. **Beds,** after #7 step 2 (`sq_ft`, `row_ft`): raised and in-ground types, area capacity, root barriers, #99
   density.
6. **Purposes:** `purpose` on spaces (a default) and on plantings (main + secondary, soil intents), the shipped list, charts per purpose, and gaps and lean weeks per purpose
   (#119). Purposes can come earlier, right after step 1, because they work with blank spaces too (everything is
   `kitchen`). Fields and acres follow beds.

## Decisions wanted
1. **Bags you own, converted: filled or empty?** garden.toml doesn't say. (a) all filled, which is today's assumption,
   so nothing changes; or (b) all empty until you say otherwise, which is safer for shopping but makes `shop` add soil
   for all of them. *My suggestion: (a), with a one-time note asking you to set `filled`.*
2. **A blank space means "any space of the right size",** so plans keep working unassigned. Or should every enabled
   planting be assigned before the report counts it? *Suggestion: blank = any, with assignment optional.*
3. **Sun categories:** full ≥ 6 h, part 3–6 h, shade < 3 h, as working estimates, marked estimated until sourced. Or do
   you want hours only?
4. **Warnings only,** never a refusal, for sun, spreading and climbing? *Suggestion: warnings.* A gardener may know
   better (a shade-tolerant cultivar, a pot sunk on a paver).
5. **Name:** `garden spaces` (plural, like the table), or `garden space`?
6. ~~Purposes~~ **Decided (2026-12-08):** kitchen, market, livestock, seed, soil. Purpose is the grower's intent: on
   the planting (defaulting from its space), **one purpose per planting** for now, with soil intents (nitrogen,
   minerals, drainage, green manure, cover).
7. ~~Lean line~~ **Decided (2026-12-08):** by default a share of the average week, averaged over the weeks that
   produce (a hobby garden may not be feeding anyone). When the grower says what they need (`garden init`, e.g. 15
   lb a week for a household), any week below the need is a lean, hunger-gap week: a 14 lb week is short. garden then
   prompts ahead, because preventing a shortfall usually means sowing two to four months before it. Per purpose
   once purposes exist (`kitchen` first; a livestock ration later). The whole-plan version is in #120.
