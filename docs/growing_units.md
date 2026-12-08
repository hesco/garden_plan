# Growing units: bags, beds, rows (#7). Design note

Status: **proposal, for the maintainer's decision.** No code changes yet. The ticket says to settle the schema now
because a rename later is costly. This note proposes one, a migration that leaves today's numbers unchanged, and the
order to build it in.

## Today
- A planting says how big it is in **bags**: `plantings.bags_to_plant`. It is 0 when disabled (rule 3).
- A variety says what a bag holds: `plants_per_bag`, `bag_size_min_gal` and `bag_size_preferred_gal`. It also gives
  `spacing_in` and `thin_to_in`, which nothing uses for bags.
- Everything downstream works in bags: plant and seed counts, yield, soil, the Budget's bags in use by week, and
  `garden shop`. There are 23 uses in `garden/`, most of them in `garden/model`.
- `garden init` already asks `growing.medium` (containers / ground / both), but only containers are planned.

## Proposal
### 1. A planting's size is an amount in a unit
Replace `bags_to_plant` with two columns:

| column | values | meaning |
|---|---|---|
| `amount` | number, 0 = disabled | how much of the unit |
| `unit` | `bag` · `sq_ft` · `row_ft` · `plants` | what the amount counts |

Plants in the planting follow from the unit and the variety:

| unit | plants | uses |
|---|---|---|
| `bag` | amount × `plants_per_bag` (as today) | preferred bag size, as today |
| `sq_ft` | amount × 144 ÷ `spacing_in`² | beds, square-foot gardens |
| `row_ft` | amount × 12 ÷ `spacing_in` | in-ground rows |
| `plants` | amount | crowns, slips, cuttings, anything counted by the plant |

Yield, seed and plants-to-buy already work from a plant count, so only the plant-count step changes. Bags-in-use and
soil stay bag-only. Bed area in use by week is the same sum as bags in use, by unit.

**Why not a "bed" unit?** Beds differ in size. Square feet and row feet are the parts of a bed a planting uses, so one
bed can hold several plantings, and a planting can say how much room it takes without the bed being described first.

### 2. Growing spaces: designed in #98
Where a planting goes, and what that space is like, is its own epic, **#98**. It covers sun, moisture, soil depth,
container material, root barriers, trellises, and filled versus empty bags, with two tables:

- `growing_space_types`: a catalogue garden ships (cloth bags by size, half barrels, galvanized raised beds, a
  double-dug bed …) with defaults and provenance;
- `growing_spaces`: this garden's spaces, each made from a type and adapted. Bags you own become a space with a count,
  replacing `growing.bags_owned` in garden.toml.

More `growing_spaces_*` tables may follow (vertical support, say). For #7 the only link is an optional `space` column
on a planting, left empty until #98 exists. Planting density (rows, square or hexagonal grids) belongs to the space:
**#99**. Soil tests and feeding schedules: **#100**.

### 3. Protection modifies dates, as an estimate
Each protection type gets a pair of Settings lines: days earlier in spring and days later in fall. These shift the
frost anchors for plantings in that space. **The values must be researched before they are used (rule 5).** Until
then they are entered as estimates and shown orange italic (rule 8), with provenance like any other estimated value.
This note deliberately doesn't propose numbers.

## Migration (schema v4)
1. `ALTER TABLE plantings RENAME COLUMN bags_to_plant TO amount`, then add `unit`, set to `bag` for every row, and an
   empty `space`. The same goes for `planting_templates`, which gain a default `unit` per crop: `plants` for crowns and
   slips, otherwise `bag`.
2. Text dumps: `plantings.csv` gets the new columns. `data import-text` accepts the old header and maps
   `bags_to_plant` to `amount` with unit `bag`, so old saves still load.
3. Workbook: until #13's writer lands, the Plantings column stays headed `bags_to_plant`, and `sheet build` and
   `sheet pull` map it. A non-bag row in a workbook build shows its unit in `notes`. The workbook is the prototype
   being retired, so it shouldn't drive the schema.
4. **Acceptance test:** with every row `unit = bag`, the model's tables (Plantings, Weekly, Budget, shopping) are
   identical before and after the migration (rule 2), as #54 checked for the formula port.

## Build order (#7)
1. Schema v4: `amount` and `unit` (and an empty `space`), with bag behaviour unchanged. This is the before/after
   identity test.
2. `sq_ft`, `row_ft` and `plants` in the model, `sq_ft` on a square grid until #99.
   `plant enable VARIETY --amount 8 --unit sq_ft`. Budget shows area in use by week next to bags.
3. Then #98 (spaces), #99 (density), protection once its numbers are researched, and #100 (soil and feeding).

## Decisions (maintainer, 2026-12-07)
1. **Amount + unit.**
2. **Spacing belongs to the space:** density strategies are #99. Until then `sq_ft` uses in-row spacing both ways.
3. **Bags you own move into the database** with growing spaces (#98): tables `growing_spaces` and
   `growing_space_types`, and more as needed. `growing.bags_owned` stays in garden.toml until then.
4. Containers first; beds and in-ground spaces follow.
