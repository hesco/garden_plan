# garden_plan — project guide for Claude

Zone 8b (Fairburn, GA / metro Atlanta) grow-bag garden plan. A LibreOffice workbook
(`garden_plan_2027.ods`) plus a reproducible Python/UNO pipeline that builds a PDF report.
See `HANDOFF.md` for current status and the pending feature spec; `README.md` and
`scripts/README.txt` for user docs.

## Layout
- `garden_plan_*.ods`, `garden_plan_*_report.pdf` at the repo root — the user's working copies; gitignored, not tracked
  (since #1). `garden sheet build` / `garden report build` write theirs to `data/local/out/`.
- `tests/fixtures/garden_plan_2027.ods` — frozen copy of the 2027 workbook: the test fixture and the acceptance baseline.
- `scripts/` — source of truth. All scripts must stay together in this one folder.
- `seed_ingest_example/` — tracked samples the seed-page parser is checked against, at least one per supported vendor
  (README.md inside). Your own fetches go to `data/local/seed_ingest/` (gitignored); `photos/` is local and gitignored.
- `garden/` — the `garden` command (Usage.md). One module per command, named after its path: `garden data dump` is
  `garden/data_dump.py`, `garden doctor` is `garden/doctor.py`; each defines TARGET, NAME, HELP, add_arguments(p),
  run(a, out) and is listed in `cli.TARGETS`. Shared logic lives in non-command modules (db, schema, textio, imp_ods,
  check, sheet, plant, uno_session, version, paths, config, workspace) and the `garden/model/` package: the
  workbook's calculations in Python, one module per sheet, cached in `calculated_*` tables and `data/local/calculated/`. Version comes from `git describe --tags`; never bump it by hand.
- `data/` — committed shared data (incl. `crops/crop_reference.json`) and the workbook template; `data/local/` is gitignored. `tests/` — `python3 -m
  unittest discover -s tests` (LibreOffice tests skip without it); `tests/acceptance_report.sh` for the report.

## Run
- Build: `garden report build` (rebuilds the workbook from the database if needed, then the PDF in
  `data/local/out/report/`); legacy: `python3 scripts/build_report.py WORKBOOK.ods out/`.
- Save: `garden save` (dump; commit shared `data/`; plan committed in `data/local` git repo or archived).
- Stage order: local_data setup -> capture -> add_plantings -> apply_changes -> split_varieties ->
  add_market_prices -> add_fm_placeholder -> local_data apply -> make_images -> insert_images ->
  print_setup -> build_appendix -> merge -> stamp_pages. Every stage must stay idempotent.
- Seeds: `scripts/seed_ingest.py fetch|apply|add|fill|rename` (edits the workbook in place, makes `.before-ingest.ods`).
- Local data: `scripts/local_data.py setup|capture|apply` preserves user edits across rebuilds.
- Dependencies: Debian + open source only (libreoffice-calc, python3-uno, pandas, odf, pypdf, matplotlib, playwright).
  Headless soffice uses a private profile and `GARDEN_UNO_PORT`. Shared helpers are in `gp_common.py`.

## Code style (the user's code review)
Write for a human reviewer (McConnell, *Code Complete*): descriptive names (`in_bag_date`, `harvest_window_end`, not
`ib`, `hwe`; no one-letter names outside a short comprehension), one idea per line, blank lines between the steps of a
function, small functions named for what they do, a docstring that says why. `garden/model/` is the reference style.

## Rules (the user's standing expectations)
1. Every change is a reproducible script applied in place. No hand-edited outputs.
2. Never regress earlier work: charts, titles, layout, columns, Weekly/Budget numbers.
   Run a before/after comparison of the report and key sheet values for every change.
3. New Plantings rows are disabled by default (`bags_to_plant` = 0); the user zeroes most rows.
4. Never overwrite user-entered data: Varieties/Settings edits, seed-packet research, in-ground plantings.
   These live in the Local data tab and are re-applied after each build.
5. Date accuracy matters. Look up current facts rather than recalling them.
6. Scripts must run on the user's Debian machine; do not add heavy or closed dependencies.
7. Do not disguise scrapers as browsers or evade bot protection; respect robots.txt. Use `--html` on saved pages.
8. Inherited/estimated values are shown orange italic; do not silently present estimates as researched.

## Direction: the `garden` API should be able to carry a GUI (#25)
The long-term aim is a cross-platform GUI client (Linux, macOS, Windows) built on this package. Code written now
should not make that harder:
- Put a command's logic in an importable function that takes plain arguments, returns data and raises `GardenError`;
  `run(a, out)` only parses, calls it and prints. Prompts only through `cli.confirm` / `cli.ask`, never mid-logic.
- No new calculation that exists only as a spreadsheet formula: the workbook's formulas (Plantings dates, yields,
  Weekly, Budget) are to be ported to Python (#25); new derived values go in Python first.
- No user-data path relative to the code (`__file__`): use `garden/paths.py` (`paths.resolve()` for the data folder,
  `paths.recommend()` per platform, `paths.crop_reference()`), `garden/config.py` for garden.toml; no Linux-only
  locations; the workspace may be anywhere (#23) and may be its own git repository (#24).
- LibreOffice/UNO, Playwright/Chromium and git are optional at run time: fail with a clear message, or fall back.
- SQLite: short transactions; another process (GUI, CLI) may have the database open.

## Workbook facts
- Plantings key: `species_variety|planting_id|row_type|planting_number` (unique). `variety` column (BC) keys into Varieties and Market Prices.
- Input columns on Plantings: species_variety, bags_to_plant, row_type, planting_number, planting_id,
  succession_interval_days, start_method, anchor, offset_days, notes, three `*_override` columns, `status`, `planted_date_actual`.
  Everything else is formulas. `planted_date_actual` overrides the computed dates.
- planting_id pattern: `slug|anchor|offset|start_method`; start-indoors + transplant pairs share one id.
- `pair_check` uses fixed ranges (`$J$5:$J$243`); Budget/Weekly formulas run to row 427.
- `copyRange` copies content and format; clear contents after copying a template row.
- Pair auto-balance macro (`GardenPairs.Pairs`, OnLoad) only fires on non-hidden loads with macros enabled.

## Git
Remote `hesco/garden_plan`, default branch master; the user tags releases (`git describe --tags`). Commit only when asked. Keep binary workbook/PDF updates deliberate.
