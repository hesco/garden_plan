# Handoff (2026-12-06)

## State
Pipeline, Local data layer, pair auto-balance macro, farmers-market placeholder pricing and
`seed_ingest.py` (VERSION 2026-12-06d) are done and pushed. The repo workbook is the build produced
from the assistant's copy; it does not include edits the user made locally since. Merge carefully.

Known caveats: 7 pre-existing half-enabled pairs flagged by pair_check; live vendor fetches were
never tested from the sandbox (parsers verified on saved HTML only); `crop_reference.json`
values are general estimates, unverified.

## Next feature (NOT started): Plantings clean-up + enable-variety
User goal: a streamlined Plantings tab with only real rows needed for the plan.

User decisions:
- Preserve the research on plantings/succession in a new hidden-from-report table, pulled back in when a variety is enabled.
- Keep rows whose pair companion is enabled (#1), rows the user changed (#2), and anything marked planned, in ground, seeded or transplanted out (#4).
- Succession plantings are prompted for with defaults the user can override (#3).
- A newly enabled row is colour-coded until the user edits it, then reverts to normal.

Plan:
1. New tab `Planting templates` (excluded from PDF in print_setup): one row per current Plantings row with crop key, species_variety, anchor, planting_number, row_type, planting_id, offset_days, succession_interval_days, start_method, notes, the three overrides.
2. `cleanup_plantings.py`: delete un-enabled rows (bags_to_plant = 0) except those protected above. Dry run by default, `--yes` to apply, `.before-cleanup.ods` backup, lock-file check, report. Rewrite `pair_check` ranges to row 427.
3. `enable_variety.py`: prompt for window (anchor/start_method), succession count, interval (defaults from templates; flags bypass prompts). Copy formulas from an existing row, insert after the crop's last row, set `status` = "new", bags 0 (or `--bags`). Skip existing rows (planting_id + planting_number + row_type). Fall back to the generic crop's templates via the alias resolver for new varieties.
4. Colour coding: cell style `GP_Draft` (light amber) with a conditional format like `AND($status="new";N($B5)=0)`; reverts when bags > 0 or status changes. No macro.
5. Test: before/after regression of report and Weekly/Budget values, idempotency, full pipeline. Update README, Read me and Columns docs.

Stats at inspection: 239 rows, 57 crops, 195 planting ids (44 pairs, 151 singles), 70 rows enabled, 7 half-enabled pairs, no status values set.
Row types: direct sow, transplant, start indoors, plant tubers/cloves, plant cuttings, plant crowns, plant slips. Anchors: NOW26, LSF27, FFF27, LSF28.
