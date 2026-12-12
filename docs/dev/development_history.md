# Development history

[Back to the README](../../README.md)

How garden got here, kept for contributors: the user docs describe garden as it is. garden began as a LibreOffice
workbook and a folder of scripts that drove it; one `garden` command, a database, and a model and report in Python
replaced them, step by step, and the office suite became optional. The tickets and pull requests named below have
the detail.

## From the workbook and its scripts to the `garden` command

What each piece of the current setup is for, and which `garden` command takes it over. *Built* means the command
exists now (0.13.0); *planned* means the legacy way is still the way.

### 7.1 Workbook tabs

| Tab | What it is for | Where it lives with `garden` | Status |
|---|---|---|---|
| Read me, Columns | Help text: how to use the workbook, one line per column | Kept in the workbook template (`data/templates/workbook.ods`); `sheet build` updates the status line | built |
| Settings | Plan dates (NOW/LSF/FFF anchors), winter stalls, bag sizes and prices, soil, month table | `settings` table (`data/local/plan/settings.csv`); edit in the sheet, `sheet pull` | built; `garden config` planned |
| Local data (+ hidden Local baseline) | Your own values that a rebuild must not overwrite, with their source | `local_data` table and per-value `provenance` (researched / estimated / user); the database is the record, so nothing is overwritten | built; legacy capture/apply still runs inside the report build |
| Varieties | One row per crop or variety: the facts (depths, spacing, days, yields) | `varieties` table (`data/crops/varieties.csv`, committed) + provenance; edit in the sheet and `sheet pull` | built; `garden crops` planned |
| Market Prices | Wholesale / retail / farmers-market prices per crop; placeholders are formulas | `market_prices` table (`data/crops/market_prices.csv`) | built; `garden prices` backlog |
| Seed vendors, Seed costs | Where seed comes from and dated price observations | `seed_vendors`, `seed_costs` (`data/seeds/`) | built: `garden seed` (#46) |
| Plantings | Every planting: when, how (seed / starts / pair), how many bags, status | `plantings` (your plan, `data/local/plan/`) from `planting_templates` (`data/templates/`); `plant enable / cleanup / status`, `sheet pull` | built |
| Weekly, Budget | Computed views: work per week, costs, yield, value, charts | Formulas in the template; `sheet build` recalculates them; the start dates in Weekly A5 / Budget A32 are in `sheet_inputs` | built |
| Plant images | Per-variety harvest charts and photos for the report | Made by the report build | planned: `garden images` |

### 7.2 Legacy scripts

| Script | What it does | `garden` command | Status |
|---|---|---|---|
| `build_report.py` | Ran the whole pipeline: workbook stages, images, PDF | `garden report build` | **removed** after 0.29.0 (#56) |
| `print_setup.py`, `build_front.py`, `build_appendix.py`, `stamp_pages.py` | Print areas and workbook PDF; cover and contents; per-variety appendix; page numbers | `garden/report/` | **removed** after 0.29.0 |
| `make_images.py`, `insert_images.py` | Harvest charts; placed them in the workbook | `garden/report/` charts | **removed** after 0.29.0 |
| `fetch_photos.py` | Wikimedia photos for the report | `garden images fetch` | **not yet ported**: #77 ports it and leaves the script as a wrapper |
| `seed_ingest.py fetch / apply / add / fill / rename` | Vendor product pages to Varieties, Seed vendors and Seed costs rows | `garden seed fetch / apply / add / fill / rename` | **ported** (#46): the script is a wrapper; `fetch` runs `garden seed fetch`, the others say which command to use |
| `local_data.py setup / capture / apply` | Protected your edits across rebuilds; status columns; pair macro | `garden data` + `garden sheet pull`; the macro ships in the template | **removed** after 0.29.0 |
| `add_market_prices.py`, `add_fm_placeholder.py` | Steps that shaped the workbook (prices, placeholder prices) | the imported data, the template and `garden/model/prices.py` | **removed** after 0.29.0 |
| `gp_common.py` | Shared UNO and layout helpers for the scripts | `garden/uno_session.py`, `garden/sheet.py` | **removed** after 0.29.0 |
| Manual edits on the Plantings tab | Adding and removing planting rows by hand | `garden plant enable / disable / cleanup` | built |

`seed_ingest.py` was a thin wrapper that called `garden seed` until #165 removed it; `fetch_photos.py` is removed by
`garden images` (#77). The report scripts were removed outright (#56).

## How the workbook came to be written without LibreOffice

Spreadsheet generator: decided to offer both. Either way the result is the same .ods workbook you plan in and
  `garden sheet pull` reads back; odfpy writes the file without running LibreOffice. LibreOffice/UNO stays (it
  recalculates while building, so the file opens with current numbers, and it runs the report build); odfpy is the
  option for machines without LibreOffice (the file recalculates when opened). The PDF report still needs LibreOffice.

Where it stands: `garden report build` has needed no LibreOffice since 0.29.0 (#56), and #97 makes `garden sheet build` write the workbook itself, with LibreOffice optional for opening it.

## The report pipeline

The old LibreOffice pipeline (`--legacy`, `--sheet FILE`, `scripts/build_report.py`) was deprecated in 0.29.0 and removed after it (#56 phase 6); asking for it says so.

## How the `garden` command came to be (the README, before #159)

The scripts are being replaced by one `garden` command; the design is in `Usage.md`. Built so far: `garden data`, `garden sheet` and `garden plant`.
It needs only Python 3.9+ (no LibreOffice) and moves the workbook's data into SQLite and sorted, diffable CSV text.

```
python3 -m venv --system-site-packages .venv && . .venv/bin/activate
pip install -e .                                   # offline: pip install --no-build-isolation -e .
garden data import-ods garden_plan_2027.ods --dry-run   # row counts and anything not imported
garden data import-ods garden_plan_2027.ods
garden data check                                  # exit 4 if it finds errors
garden data dump                                   # writes data/**/*.csv and data/manifest.json
```

`garden sheet template garden_plan_2027.ods` makes the workbook template (committed as `data/templates/workbook.ods`),
`garden sheet build` generates the workbook from the database, and `garden sheet pull` reads your edits back
(see Usage.md 5.7; build needs LibreOffice and python3-uno).

`garden plant enable "Arugula 'Wild Rocket'"` adds a variety's plantings from the planting templates (highlighted
in the sheet until you set bags), `garden plant cleanup --yes` removes rows you are not planting (their inputs stay in
the templates), `garden plant list|templates|status|disable` do the rest (Usage.md 5.6).

`garden data load` rebuilds `data/local/garden.sqlite` from the text (`--merge` upserts into the existing one),
`dump --check` exits 4 if the text is stale, `migrate` upgrades an older database, `schema` prints the tables and
`sql "SELECT ..."` runs a read-only query. `data/local/` (your plan, the database, backups) is gitignored.
See *Running the tests* below.
`garden report build` makes the PDF from the database in seconds, without LibreOffice (Usage.md 5.8), `garden save`
dumps the text, commits the shared `data/` and versions or archives your plan (Usage.md 5.8, 5.9).
`garden init` creates a garden for a new gardener (asks plan year, site, what you grow; no plantings yet; Usage.md 5.1).
`garden config paths` shows where garden finds the program, your garden and its data on this computer, and
`garden config show|get|set` read and change your garden's `garden.toml`.
For a US postal code, `garden init` and `garden config zone` look up the hardiness zone, latitude and frost dates
offline (frost dates at 30 % probability by default, the Almanac's choice; `site.frost_probability` 50 is the median,
10 the most cautious; Usage.md 5.2). Sources and terms: `data/zones/SOURCES.md`.
`garden doctor` checks the installation (virtualenv, LibreOffice, report tools) and the data.
Report-level check: `sh tests/acceptance_report.sh [WORKBOOK.ods]`.

## The repository's layout (the README, before #159)

- the workbook (LibreOffice Calc; not tracked, `garden sheet build` makes it in `data/local/out/`; your own copy may sit here as `garden_plan_2027.ods`, gitignored): Varieties, Plantings, Market Prices, Seed vendors, Seed costs, Settings, Local data, Budget, Weekly and more.
- the report PDF (not tracked; `garden report build` writes it to `data/local/out/report/`): cover, budget and charts, settings, variety summaries, appendices.
- `tests/fixtures/garden_plan_2027.ods` - frozen copy of the 2027 workbook used by the tests.
- `scripts/` - `fetch_photos.py` (plant photos for the report) and the `seed_ingest.py` wrapper; `scripts/README.txt`. The report is `garden report build` (no LibreOffice); the old `build_report.py` pipeline was removed after 0.29.0.
  - `garden seed` reads seed-vendor product pages into the varieties, seed vendors and seed costs tables (`fetch`, `apply`, `add`, `fill`, `rename`; Usage.md 5.4); `data/crops/crop_reference.json` holds generic crop profiles. `seed_ingest.py` remains as a wrapper.
- `seed_ingest_example/` - parser fixtures: excerpts of saved vendor pages and the records they must give, at least one per supported vendor. Seed facts are in `data/seeds/`; your own fetches go to `data/local/seed_ingest/`.

## The scripts that built the report

The report is `garden report build` (garden/report/, no LibreOffice; Usage.md 5.8). The old LibreOffice pipeline that
lived here (build_report.py and its stages: local_data, add_market_prices, add_fm_placeholder, make_images,
insert_images, print_setup, build_appendix, build_front, stamp_pages, gp_common) was deprecated in 0.29.0 and removed
after it (#56 phase 6). Its last report of the 2027 fixture is kept as values in
tests/fixtures/legacy_report_values_2027.json, which tests/acceptance_report.sh checks the new report against.
