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

## Update 2026-12-06 (later): issue #003 `garden data` in progress
Design: see Usage.md and docs/issues/ (14 drafts; the user creates the GitHub issues from them).
Repo is on branch `master` (the remote has no `main`). `git fetch origin master` if plain fetch errors.

Written so far (stdlib only, untested, uncommitted before this commit) in `garden/`:
- `odsread.py`: reads .ods values and whether each cell is a formula (no LibreOffice needed).
- `schema.py`: schema v1 (input columns only), table -> dump path map, TEXT_COLS, valid statuses.
- `textio.py`: deterministic CSV dump/read with number coercion that round-trips.
- `db.py`: paths, backup, connect, create_fresh, insert, counts.
- `imp_ods.py`: maps Settings, Varieties, Market Prices, Seed vendors/costs, Plantings, Local data from the workbook; builds planting_templates from Plantings.
- `check.py`: crop missing, half-enabled pairs, anchors, status/date format, vendors, duplicate costs, Amazon price == 10.00 warning.

Still to write: `cli.py` (argparse: `garden data dump|load|migrate|check|import-ods|schema|sql`, global switches, other targets print "planned"), `pyproject.toml` (entry point `garden`, no dependencies), then test: import-ods -> dump -> load -> dump must be byte-identical; check the 7 half-enabled pairs are reported; idempotent re-import; update README.
Dump layout: data/crops/{varieties,market_prices}.csv, data/seeds/{vendors,costs}.csv, data/templates/planting_templates.csv, data/local/plan/{plantings,settings,local_data}.csv, data/manifest.json. DB: data/local/garden.sqlite. `ord` column keeps original row order (10, 20, ...).
Workbook facts found: Plantings header on row 4 (239 data rows), Varieties 80 rows (formula cols: plantings, bags_enabled), Market Prices 57 rows (several formula cols; stats block in unnamed columns is not imported), Seed costs 43 rows (formula cols: usd_per_1000_seeds, usd_per_oz, latest_for_vendor), Settings is free-form blocks (stored by line number; formula cells flagged in formula_cols).
