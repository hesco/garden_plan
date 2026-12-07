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

## Update 2026-12-07 (later): issue #9 garden init on branch issue-9-init (includes #30's commit)
garden/workspace.py (logic, importable) + garden/init.py (questions). Shipped data/templates/settings.csv = the 2027
Settings (from the fixture); plan_settings() renames anchors and moves dates by the year offset; season ranges
"2026-27" in help texts move as pairs. plant.year_delta()/shift_anchor(): enable/templates translate template
anchors (LSF27 -> LSF28 for a 2028 plan). Checked: a 2028 garden builds a workbook whose Napoli dates come from
LSF28 (2028-02-19). Open: workbook texts and file names still say 2027 (#32).

## Update 2026-12-07: issue #8 (postal-code lookup) on branch issue-8-site-lookup (on top of #30, #9)
Accepted plan: offline tables in the program's data store (data/zones/, never copied into a garden), built by
`garden site build` (stdlib; robots.txt honoured; honest User-Agent) from PRISM's PHZM 2023 ZIP listings,
the Census 2026 ZCTA gazetteer and NOAA 1991-2020 normals (AWS Open Data copy: NCEI disallows /data to robots).
Frost dates at site.frost_probability 30 (default; Almanac), 50 (median) or 10 (cautious); note shown in init,
`config show --all`, `config zone`, garden.toml. garden/site.py lookup; init offers looked-up defaults;
`garden config zone [--postal] [--probability]`. **The tables are not built yet**: the sandbox has no network, so run
`garden site build` on a networked machine, check its printed sample ZIPs against
planthardiness.ars.usda.gov and NOAA. data/zones/ is gitignored: a generated artifact built for each release and
shipped in the package (Package.md). Unverified: whether NOAA writes the dates as MMDD or day
of year (the script detects it and stops if unclear). Not yet: moving an existing plan's Settings dates.

## Update 2026-12-07: issue #30 (platform paths, config) on branch issue-30-paths; #9 (garden init) next
User answers: Python stays >= 3.9 (tomllib on 3.11+, tomli on 3.9/3.10 via pyproject marker; a venv reuses the system
Python, so the system version matters: Ubuntu 22.04 = 3.10). Assumed (user left open): a garden is a folder with
garden.toml at its top and data/ inside, remembered in a per-user config file; init asks zone/frost/latitude
directly (postal lookup later, #8); any plan year (anchors renamed by year offset).
Built: garden/paths.py (resolve order: --data-dir, GARDEN_HOME, nearest garden.toml, ./data, default garden),
garden/config.py (read via tomllib/tomli, small writer, typed KEYS), garden config show|get|set|paths, doctor lines,
plant enable/templates and seed_ingest.py find crop_reference.json and the seed cache via the data folder.

## Update 2026-12-06 (night): issue #1 work (branch issue-1-report-save, stacked on issue-2-cli-modules)
- `garden report build` (garden/report_build.py): rebuilds the workbook when the DB moved since its stamp, refuses
  un-pulled edits (--force), --sheet FILE for any workbook; runs scripts/build_report.py with sys.executable into
  data/local/out/report/. Verified from a venv made with /usr/bin/python3 --system-site-packages: 58 pages, text equal
  to the legacy report of the fixture except the timestamp and the Appendix C status line.
- `garden save` (garden/save.py): dump; commit changed shared data/ paths only; plan committed in data/local git repo
  (--init-local) or archived to data/local/backup/plan-*.tar.gz.
- garden_plan_2027.ods moved to tests/fixtures/ (test fixture, acceptance baseline); the report PDF untracked;
  /garden_plan_*.ods and /garden_plan_*_report.pdf gitignored, so a working copy at the root stays local.
- data/ regenerated at schema v2 from the fixture (identical content; seeds/costs.csv gains ord in workbook order).
- scripts/crop_reference.json -> data/crops/crop_reference.json (seed_ingest.py looks there first, then beside itself).
- User decision: seed_ingest_example/ stays (tracked parser samples, one or more per vendor; README.md inside); your
  fetches default to data/local/seed_ingest/; old ./seed_ingest (repo root, scripts/, cwd) moved there on the next fetch
  (never overwriting); doctor warns while an old cache exists. PR #21 (rename to seed_ingest/) is superseded.
- `garden data sql` handles .tables, .schema [T], .indexes [T], .help (no sqlite3 program needed).

## Update 2026-12-06 (evening): issue #2 work: one module per command, garden doctor
cli.py now holds only the parser, global switches, Out, exit codes and shared prompts; each command is
garden/<target>_<sub>.py (TARGETS in cli.py). `garden doctor` checks virtualenv (FAIL outside one, or without
--system-site-packages), LibreOffice/uno, report modules, Chromium, schema versions, dump staleness, data check.
--no-color is kept; colour output (red/yellow/green) is in the Usage.md backlog. Next: issue #1 PR (report build,
save, fixtures and untracking the .ods/PDF, regenerated data/, crop_reference.json to data/crops) stacked on this.

## Update 2026-12-06 (afternoon): status direct-sown; units; odfpy decision
Status values: new, planned, seeded (sown indoors), transplanted, direct-sown, harvesting, done. The old "in ground" is
mapped by row type (start indoors -> seeded, transplant -> transplanted, else direct-sown) on import and pull, warned
by check, refused by `plant status --set`. sheet build sets the Plantings status dropdown and the Columns tab line;
scripts/local_data.py (dropdown + Columns text for new workbooks) and scripts/build_appendix.py (Appendix D label shows
the status) follow. Report change on the repo workbook: Appendix C (Column guide) status line only.
User decisions recorded in Usage.md section 8: beds/rows have dimensions, plant counts come from crop spacing; the
sheet generator will be offered both ways (LibreOffice/UNO and odfpy), the workbook stays the planning surface.
Tests: garden commands close their SQLite connections (no ResourceWarning).

## Update 2026-12-06 (early afternoon): version from git tags
The user tags releases (0.10.0, 0.11.0, 0.12.0, no "v"). `garden --version` prints `git describe --tags --dirty`;
garden.__version__ (read by pyproject.toml) is the PEP 440 form (0.12.0.post3+gb701399). Do not bump versions by hand.
schema.SCHEMA_VERSION is separate: the integer that `garden data migrate` steps through.
data/crops, data/seeds, data/templates and data/manifest.json are meant to be committed (shared reference data);
generate them from the user's working workbook (import-ods, dump, sheet template), not from the repo's older copy.

## Update 2026-12-06 (late morning): issue #4 `garden plant` done (branch `issue-4-plant`, stacked on `issue-10-sheet`)
Built: `garden/plant.py`; `garden plant enable|disable|cleanup|list|templates|status`; sheet build now (a) puts the
`GP_Draft` rule (light amber, AND($BO5="new";N($B5)=0)) first in each of the 4 Plantings conditional formats and
stretches formats that stopped at row 243 to 427, (b) writes pair_check over $5:$427 on every build, (c) drops template
rows the database no longer has (not on Market Prices, whose rows 5-9 hold the stats block).
LibreOffice API notes: XConditionalFormat.createEntry ignores its position (appends): build shifts the rules down.
Per-range XSheetConditionalEntries splits sheet-level formats into overlapping pieces: do not use it.
Verified: tests/test_plant.py (6), tests/test_sheet.py test_enable_cleanup_build; on the repo workbook cleanup removes 162
rows and keeps 86 (70 enabled, 7 pair partners, 9 drafts), and Weekly/Budget are identical before and after; the legacy
report builds from the cleaned workbook (54 pages; Budget pages identical apart from "Page N of 54").
acceptance_report.sh unchanged after #4 (text identical but the timestamp).
Not done: the workbook's own Read me / Columns tabs still describe status as planned/in ground/harvesting/done and do
not mention `new`/GP_Draft (they live in the template; change them in your workbook and regenerate the template).
Open: whether `pull` should turn status `new` into `planned` when you set bags on a draft row (now it stays `new`).

## Update 2026-12-06 (afternoon): issue #10 `garden sheet` done (branch `issue-10-sheet`); completes #3's acceptance test
Built: `garden/sheet.py`, `garden/uno_session.py` (private headless soffice, like build_report.py); `garden sheet
template|build|pull|status|open`; committed template `data/templates/workbook.ods` (300 KB, no data, made from the repo
workbook: regenerate from your working copy with `garden sheet template FILE.ods`).
Schema v2: `ord` on seed_costs and local_data keeps the workbook's row order (migration from v1 tested).
Import changes: Settings column a is no longer text (bag sizes and month numbers are numbers the Budget looks up);
Local data rows that disagree with their cell are reconciled the way legacy capture+apply would (5 date_confidence rows
in the repo workbook: the cell, which carries "(unverified)", wins); `check` warns about such rows and NOT FOUND keys.
Acceptance (tests/test_sheet.py, tests/acceptance_report.sh), repo workbook:
- build vs the source as LibreOffice recalculates it: Weekly, Budget, Plantings, Varieties, Market Prices, Settings,
  Read me, Columns identical cell for cell. The source's stored values were stale on Plantings row 22 (6 cells).
- Intended differences: Seed costs J12:J16 (all rows now use 28.349523 g/oz), N35 (a typed value where the
  latest_for_vendor formula belongs; now "latest", correct), Local data D29/D34/D40/D43/D74 (reconciled, above).
- Legacy build_report.py on source and on built: 58 pages, text identical except the cover timestamp; pixels identical
  except the timestamp and page 56, where 3 rows are 0.2 mm taller: the source measured rows 236/241/243 at 487 twips,
  other identical rows at 499; the build re-measures all rows (499).
- Estimate markers: all 327 orange-italic cells kept; 46 values read from a vendor page lose a leftover orange colour;
  25 inherited/derived values that had lost their marker get it (rule 8). Open question for the user: the 57 generic
  "(variety TBD)" rows are estimates too but are not marked (marking them would make most of Varieties orange).
Sandbox notes: /usr/local/bin/python3 segfaults in UNO; use /usr/bin/python3 for build_report. local_data.py
segfaults at exit about 1 run in 6 (source and built alike); acceptance_report.sh retries.
Next: #4 (plant enable/cleanup/templates/draft highlight) on top of `sheet build` (rows beyond the template work).

## Update 2026-12-06 (latest): issue #3 `garden data` done (branch `issue-3-garden-data`, PR open)
Built: `garden/cli.py` (argparse; `garden data dump|load|migrate|check|import-ods|schema|sql`; global switches before or
after the target; exit codes 0-4; other targets print "planned" and exit 1), `pyproject.toml` (entry point `garden`,
no dependencies), `tests/test_data.py` (18 stdlib unittest tests on the repo workbook, ~4 s).
Verified on garden_plan_2027.ods: import 239 plantings / 80 varieties / 57 prices / 43 costs / 3 vendors / 445 local
rows; every typed input cell is imported or named in the report (only Market Prices `placeholder_ratio_stats` labels and
one Seed costs `latest_for_vendor` value are not); dump -> load -> dump byte-identical; re-import idempotent;
`check` = 0 errors and exactly the 7 out-of-sync pairs the sheet's banner reports.
Changes to the earlier draft: new tables `provenance` (per crop value) and `sheet_inputs` (Weekly A5 and Budget A32
week-start dates, which the Weekly/Budget numbers depend on); pairs grouped by planting_id like the sheet's pair_check
(lone transplant rows are bought starts, not errors); numbers dumped in shortest round-trip form and read back as
numbers only when written exactly that way; `ord` is NUMERIC; import/load write a temp DB then swap it in.
Open: the issue's acceptance test (import, then `garden sheet build`, reproduces Weekly/Budget exactly) needs `sheet build`
(issue for 010); the lossless-input test is the proxy until then. Settings cells keep values, not cell types (a date is
stored as YYYY-MM-DD text): sheet build must write anchor/stall dates back as dates. Provenance of crop values without
a Local data row defaults to estimated; the user may want to mark some as researched (`garden crops set`, planned).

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
