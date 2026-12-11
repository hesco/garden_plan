# garden plant: enable a variety, clean up un-enabled rows, planting templates, draft highlight
Labels: feature, plant, next

## Goal
A streamlined Plantings tab with only real rows. Enable any variety, with its succession plantings, by adding rows; a newly added row is colour-coded until the user has edited it.

## Behaviour
- **Planting templates** table, excluded from the report: one row per current Plantings row (crop key, species_variety, anchor, planting_number, row_type, planting_id, offset_days, succession_interval_days, start_method, notes, the three overrides). Preserves the planting/succession research.
- `garden plant enable VARIETY`: prompts (with defaults, override allowed) for window, number of successions and interval; flags bypass prompts. Adds rows with `status="new"` and 0 bags (or `--bags`). Never duplicates (match planting_id + planting_number + row_type). Varieties without templates fall back to the generic crop via the alias resolver and say so.
- `garden plant cleanup [--yes]`: remove rows with 0 bags (dry run default, backup) EXCEPT: pair companion enabled; rows the user changed; any status (planned, new, seeded, transplanted, in ground, harvesting, done) or planted_date_actual.
- Draft highlight: cell style `GP_Draft` (light amber) via conditional format such as `AND($status="new";N($B5)=0)`; reverts when bags > 0 or status changes. No macro.
- Extend `pair_check` ranges (currently fixed `$J$5:$J$243`) to cover all rows.
Acceptance: before/after regression of report and Weekly/Budget; idempotent re-run.
