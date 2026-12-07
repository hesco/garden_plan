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

### 2. Named growing spaces (optional, for protection and capacity)
A new table, `growing_spaces`, in `local/plan/growing_spaces.csv`:

| column | example |
|---|---|
| `space` | `east bed` |
| `kind` | `bag` · `bed` · `row` |
| `size` | 32 (sq ft for a bed, row feet for a row, gallons for a bag size) |
| `count` | 1 (bags of that size you own: this replaces `growing.bags_owned` in time) |
| `protection` | `none` · `cold frame` · `low tunnel` · `row cover` · `greenhouse` |
| `notes` | |

A planting may name a `space`. When it does, the model can:
- check capacity, so that week by week the plantings in a bed never use more square feet than the bed has;
- apply the space's protection to dates.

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

## Build order
1. Schema v4, with `amount` and `unit`, bag behaviour unchanged. This is the before/after identity test.
2. `sq_ft`, `row_ft` and `plants` in the model. `plant enable VARIETY --amount 8 --unit sq_ft`. Budget shows area in
   use by week next to bags.
3. `growing_spaces` and `garden beds add|list|set` (#14 "beds"). `growing.medium` = ground or both makes `init`
   offer a first bed.
4. Capacity warnings by week. `garden shop` adds soil or compost for new beds by area × depth.
5. Protection, once its numbers have been researched.

## Questions for the maintainer
1. **Amount + unit**, as above, or keep a bag count and add separate bed and row columns? I recommend amount + unit:
   it's one rename, and every later step builds on it.
2. Spacing for `sq_ft`: use `spacing_in` (in the row) for both directions, or add a row spacing column for crops whose
   rows are wider than their in-row spacing?
3. Should `growing_spaces.count` replace `growing.bags_owned` in garden.toml, so that bags you own live with the plan
   data? If so, that happens in step 3.
