# garden — usage and design

> **Status: design document.** This describes the *intended* interface of the `garden`
> command. Today the project is a set of scripts under `scripts/` (`build_report.py`,
> `seed_ingest.py`, `local_data.py`, ...). Each target below says which script it replaces.
> Where a command is not built yet it is marked *(planned)*; items in the backlog are marked *(backlog)*.

## 1. What garden is

`garden` helps you plan a container (grow-bag) or in-ground garden for your climate: which
varieties to grow, when to start and plant them, how many bags or beds to commit, what it costs,
and when you will harvest. It produces a spreadsheet to make decisions in and a PDF report to keep.

Ideas the whole tool is built on:

- **Text is the record, everything else is generated.** Your data is stored as sorted CSV/JSON text
  that diffs cleanly in git. The SQLite database, the `.ods` workbook and the PDF are generated from
  it and are gitignored.
- **SQLite is the working store.** `garden data dump` writes it out as text; `garden data load` rebuilds it.
- **The spreadsheet is a view plus a small data-entry surface.** You edit only a few columns
  (`bags_to_plant`, `status`, `planted_date_actual`, notes, overrides); `garden sheet pull` brings them back.
- **Nothing you entered is overwritten.** Research, local observations and in-ground plantings are protected.
- **Dates hang on anchors**, not fixed calendar dates: `NOW`, `LSF` (last spring frost), `FFF` (first fall frost),
  each qualified by year (`LSF27`). Changing your zone or frost dates moves every planting.
- **Estimates are labelled.** Every value carries a provenance: `researched`, `estimated` or `user`.
  Estimated values are shown orange italic in the sheet and report.
- **New plantings start disabled** (0 growing units) and highlighted until you accept them.

## 2. Install

```
sudo apt install libreoffice-calc python3-uno python3-pandas python3-odf python3-pypdf python3-matplotlib python3-venv
git clone https://github.com/hesco/garden_plan && cd garden_plan
python3 -m venv --system-site-packages .venv && . .venv/bin/activate
pip install -e .            # installs the `garden` command (planned)
garden doctor               # verifies dependencies (planned)
```

## 3. Layout

A garden is a folder (default `~/Documents/garden_plan/`, see `garden config paths`) holding `garden.toml` and a data
folder. This repository's own `data/` has the same layout, so a checkout works as a garden too.

```
garden.toml                your garden's settings (garden config); absent in a plain checkout
data/                      committed: shared facts
  crops/                   varieties, market prices, provenance, crop_reference.json (aliases, generic profiles)
  templates/               planting templates: windows, succession, offsets per crop
  zones/                   postal code -> zone, latitude, frost dates (program data, generated and gitignored: built by
                           `garden site build`, shipped in the package; never copied into a garden; SOURCES.md)
  seeds/                   vendors.csv, costs.csv (dated observations), varieties.csv
data/local/                gitignored: your garden
  garden.toml              location, zone, frost dates, units, currency, plan year
  garden.sqlite            working store (generated)
  plan/                    your choices as text: plantings.csv, settings.csv, observations.csv
  seed_ingest/             fetched pages and JSON (cache; `seed_ingest.py fetch` writes here; older ./seed_ingest
                           folders are moved here on the next fetch). Tracked samples: seed_ingest_example/
  out/                     garden_plan_<year>.ods, report PDF
```

`data/local/plan/` is text and is what you version if you keep your own garden in git
(`garden save`, section 5.9). `data/` itself holds only facts and dates, never saved vendor pages.

## 4. Conventions common to every target

```
garden [GLOBAL] <target> <subcommand> [OPTIONS]
garden --help        garden <target> --help        garden <target> <subcommand> --help
```

| Switch | Meaning |
|---|---|
| `--data-dir DIR` | The data folder. Without it garden uses, in order: `$GARDEN_HOME`; the nearest `garden.toml` at or above the current folder (its `[paths] data`, default `data`); the default garden remembered by `garden init`. A bare `./data` is never used: in the program's own folder it is the program's data, not a garden (use `--data-dir data` to work on it deliberately). `garden config paths` shows which one is in use. |
| `--dry-run` | Show what would change; write nothing. Default for anything that deletes or rewrites. |
| `--yes`, `-y` | Apply without prompting. Required in non-interactive runs. |
| `--verbose`, `-v` / `--quiet`, `-q` | Output level. |
| `--no-color` | Plain output. On a terminal, lines starting FAIL or ERROR are red, WARN yellow and ok green, and error messages red; never into a pipe or a file, with `--no-color`, or with `NO_COLOR` set. |

Rules: destructive commands default to a dry run and make a timestamped backup under `data/local/backup/`
before applying. Exit code 0 = success, 1 = error, 2 = usage error, 3 = nothing to do, 4 = check found problems.

## 5. Targets

### 5.1 `garden init` — create a garden (replaces: manual workbook setup) *(built)*

```
garden init [DIR] [--year 2027] [--postal 30213] [--frost-probability 10|30|50] [--zone 8b] [--latitude 33.5]
            [--last-spring-frost MM-DD] [--first-fall-frost MM-DD]
            [--medium containers|ground|both] [--bag-sizes 5,7,10] [--perennials yes|no]
            [--start-from seed|starts|both] [--units imperial|metric] [--currency USD] [--market-region TEXT]
            [--start-date YYYY-MM-DD] [--non-interactive] [--no-default] [--from-ods FILE] [--no-git] [--link | --no-link]
```

`DIR` defaults to the folder recommended for this computer (`garden config paths`; `~/Documents/garden_plan` on
Linux and macOS). Every question has a default and a flag; `--non-interactive` (or `--yes`) asks nothing. For a US
postal code, zone, latitude and frost dates are looked up offline (see 5.2, `config zone`) and offered as the
defaults; a flag or a typed answer wins, and `site.source` records where each value came from (and which you changed).
Without a postal code, or outside the US, the defaults are Fairburn, GA, zone 8b.

It copies the shipped reference data into `DIR/data/` (files already there are kept, never overwritten), builds the
database with **Settings for your plan year** and **no plantings**, writes the text, writes `garden.toml` (last, so a
failed init can simply be run again) and remembers the garden as your default (`--no-default` skips that), so
`garden` finds it from any folder. `--from-ods` then imports a garden_plan workbook into the new garden.
Last it checks the `garden` command (#36): a link to this program's `venv/bin/garden`. A link that already works is
kept (the first on PATH); otherwise it goes in `/usr/local/bin` when you can write there, else `~/.local/bin`. Missing
or broken: init offers to fix it (`--link` without asking, `--no-link` to leave it); a real file is never replaced. It
also reports a broken or foreign `garden` elsewhere (e.g. a stale `/usr/local/bin/garden`, with the `sudo rm` line)
and warns when the `garden` your PATH finds is not this program. `garden doctor` reports the same, and
`garden doctor --fix-link` repairs the link at any time, with or without a garden. On Windows the program's `Scripts`
folder goes on PATH instead. If your shell says `garden: No such file or directory` after a link moved, it remembers
the old path: `hash -r`.

Plan years: the shipped templates and Settings (`data/templates/settings.csv`) are written for 2027. For another
year the anchors are renamed and their dates moved (a 2028 plan has NOW27, LSF28, FFF28, LSF29; the frost dates come
from your answers, the plan start is today when that is in season, and the winter-stall dates and week starts move
with it). `garden plant enable` and `plant templates` translate the templates' anchors the same way.

### 5.2 `garden config` — settings and where things live *(built)*

```
garden config show [--all]        # this garden's garden.toml; --all adds the settings left at defaults, with help
garden config get KEY             # e.g. plan.year, site.zone, growing.bag_sizes
garden config set KEY VALUE       # validated, e.g. site.last_spring_frost 04-02, growing.bag_sizes 5,7,10
garden config paths [--os linux|macos|windows]
garden config zone [--postal CODE] [--probability 10|30|50]   # zone, latitude, frost dates from the postal code
```

`config zone` (US only, offline) shows what it would change in `garden.toml` and asks first (`--yes`, `--dry-run`).
Zone: USDA Plant Hardiness Zone Map 2023 by ZIP code (PRISM, Oregon State; not the official map). Latitude: the
Census ZIP-code area's centre. Frost dates: NOAA 1991-2020 climate normals for the nearest weather station (the
output says which, and how far), at the probability in `site.frost_probability`:

| `site.frost_probability` | meaning |
|---|---|
| 50 | the median date: half of years have a later last spring frost (an earlier first fall frost) |
| **30** (default) | the threshold the Old Farmer's Almanac uses: 3 years in 10 are later in spring / earlier in fall |
| 10 | the most cautious: only 1 year in 10 |

To change it: `garden config set site.frost_probability 10`, then `garden config zone` (or `garden config zone
--probability 10`, which does both). The tables live with the program (`data/zones/`, built by
`garden site build`; sources and terms in `data/zones/SOURCES.md`), not in your garden.

```
garden site lookup ZIP [--probability 10|30|50]   # what the tables say for a ZIP code; changes nothing
garden site build [--cache DIR] [--out DIR] [--prism-dir DIR] [--gazetteer FILE] [--normals FILE]   # maintainers
```

`site build` downloads the three sources (about 60 MB) into your cache folder (`garden config paths`), honouring each
site's robots.txt, reuses what is already there, writes `data/zones/` in the program folder (generated, gitignored; shipped in the package, see Package.md) and prints sample ZIP codes
to check against planthardiness.ars.usda.gov before a release ships them.

Each ZIP code gets the nearest NOAA station with frost data within 150 km, by distance alone. `site lookup` (and
`init --postal`, `config zone`) also give that station's elevation (`station_elevation_m`, "… at 984 ft"). In hilly
country, compare it with your own: a few hundred metres can move frost dates by weeks (#51). Tables built before this
have no elevation; run `garden site build` again to add it.

Settings (`config show --all` lists them): `plan.year`; `site.postal_code`, `country`, `zone`, `latitude`,
`last_spring_frost`, `first_fall_frost` (MM-DD), `frost_probability` (10/30/50), `source`; `growing.medium` (containers / ground / both), `bag_sizes`,
`perennials`, `start_from` (seed / starts / both); `units.system`, `units.currency`; `market.region`;
`paths.data` (the data folder, relative to garden.toml), `paths.code` (the program that made the garden).

`config paths` shows the platform, the program folder, the data folder in use and the rule that chose it, the garden
(the folder holding `garden.toml`), the per-user file that remembers your default garden, and the locations
recommended for the platform (`garden init` proposes them):

| | Linux | macOS | Windows |
|---|---|---|---|
| your garden | `~/Documents/garden_plan` (your Documents folder, per xdg-user-dirs) | `~/Documents/garden_plan` | `%USERPROFILE%\Documents\garden_plan` |
| the program | `/usr/local/garden` (all users) or `~/.local/share/garden` | `~/Library/Application Support/garden/program` | `%LOCALAPPDATA%\Programs\garden` |
| the command | link `/usr/local/bin/garden` to the program's `venv/bin/garden` | same | `...\venv\Scripts\garden.exe` (add to PATH) |
| default garden file | `~/.config/garden/config.toml` | `~/Library/Application Support/garden/config.toml` | `%APPDATA%\garden\config.toml` |

**A frost date change moves the plan (#40).** `config set site.last_spring_frost` (or `first_fall_frost`), and
`config zone` when the lookup brings new frost dates, move the anchors on Settings (LSF27, LSF28 ... or FFF27 ...) and
every planting counted from them. Before writing, they show what moves and ask (`--yes` skips the question; without a
terminal and without `--yes` they write nothing and exit 3; `--dry-run` only shows):

```
site.last_spring_frost: "03-20" -> "04-01"
Anchors:
  LSF27  2027-03-20 -> 2027-04-01  (+12 days)
  LSF28  2028-03-20 -> 2028-04-01  (+12 days)
Plantings that move (2):
  beets|LSF27|-7|direct          direct sow     #2   sow 2027-03-13 -> 2027-03-25
  beets|LSF27|14|direct          direct sow     #3   sow 2027-04-03 -> 2027-04-15
Not moved: 1 already planted; 2 on other anchors.
```

Listed are the enabled plantings (bags above 0); rows with 0 bags follow the anchors and are counted. Plantings with an
actual planting date (`garden plant status ... --date`) keep it. Then garden.toml, Settings, the text dump and the
calculated values (5.3.1) are written; `garden sheet build` brings the workbook up to date. A zone change alone moves
no dates; latitude does not either; `plan.year` is recorded, but a plan for another year is a new garden
(`garden init --year`). The logic is `garden/reanchor.py` (`preview()` returns the report as data, `apply()` writes).

### 5.3 `garden data` — the database and its text form *(built)*

```
garden data dump [--check]          # write sorted CSV/JSON text; --check fails if the dump is stale
garden data load [--replace|--merge]  # rebuild garden.sqlite from the text
garden data migrate                 # apply schema migrations (PRAGMA user_version); backs up first
garden data check                   # integrity: duplicate planting keys, unmatched pairs, missing varieties,
                                    #   orphan costs, placeholder values, impossible dates
garden data calculate [--force]     # dates, yields, Weekly and Budget in Python; keeps the results (5.3.1)
garden data import-ods FILE         # migrate an existing workbook into the database (see 6.1)
garden data schema                  # print the schema
garden data export-shared [-o FILE] # your corrections to the shared data, as a patch for the project (#71)
garden data import-shared PATCH [--yes]   # maintainer, in a checkout: apply such a patch to data/
garden data sql "SELECT ..."        # read-only query, for people who speak SQL
```

Dumps are deterministic (sorted by key, stable column order) so git diffs show real changes only.
`dump -> load -> dump` is byte-identical. Text files:

| Table | File | Key |
|---|---|---|
| varieties, market_prices | `data/crops/varieties.csv`, `market_prices.csv` | variety (`ord` keeps sheet order) |
| provenance | `data/crops/provenance.csv` | table, key, column: `researched` / `estimated` / `user` per crop value |
| seed_vendors, seed_costs | `data/seeds/vendors.csv`, `costs.csv` | vendor; costs by whole row |
| planting_templates | `data/templates/planting_templates.csv` | planting key |
| plantings, settings, local_data | `data/local/plan/*.csv` | planting key; Settings line number; whole row |
| sheet_inputs | `data/local/plan/sheet_inputs.csv` | sheet, cell (hand-entered week-start dates on Weekly and Budget) |
| variety_photos | `data/local/plan/variety_photos.csv` | variety, file (the vendor's product photos, #27; schema v3) |

`load` refuses to replace a database that holds changes not yet dumped unless you pass `--yes` (a backup is made first).
Import marks a variety value `researched` only when Local data records a vendor page as its source; values inherited from
a generic row, derived, or with no recorded source are `estimated`.

#### 5.3.1 Calculated values (#54)

What the workbook's formulas work out is calculated in Python (`garden/model/`, one module per sheet): planting dates,
cold-soil and winter-stall delays, harvest windows, quantities, yields and values, the pair check, Market Prices
placeholders, Seed costs per 1000 seeds and per ounce, Weekly and Budget. `tests/test_model.py` checks every value
against what LibreOffice calculated in the 2027 workbook.

The results are kept, not recalculated on every read: in the database (tables `calculated_*`) and as text in
`data/local/calculated/` (`plantings.csv`, `weekly.csv`, `budget_weeks.csv`, `budget_bag_sizes.csv`,
`market_prices.csv`, `seed_costs.csv`, `seed_vendors.csv`, `varieties.csv`, `summary.csv`). They are calculated again
when an input changed: by `garden data calculate`, `garden data dump`, `garden save` and `garden plant list --dates`.
The workbook still calculates its own copies with formulas while it is the planning tool.

#### 5.3.2 Sending corrections back (`export-shared`, `import-shared`)

Your garden keeps its own copy of the shared data (crops, seeds, templates, `crop_reference.json`). A correction you
make there (`garden crops set`, a seed price, an alias) can be offered back to the project: `garden data
export-shared` compares your garden's database with the data the program shipped and writes a JSON patch of the rows
added, changed (only the changed columns, old and new) and removed, and the crops and aliases of
`crop_reference.json`; added rows still holding estimated values are flagged. Attach the file to an issue. The
maintainer runs `garden --data-dir data data import-shared FILE` in a code checkout (a dry run; `--yes` writes): a row
whose current values are not the ones the patch started from is a conflict, listed and left alone; the rest is written
in the same order `garden data dump` uses, so `git diff data/` shows exactly the corrections. A patch, not a git
merge, because the garden's repository and the program's have unrelated histories.

### 5.4 `garden seed` — seeds, crowns, cuttings and their prices (replaces: `seed_ingest.py`) *(built, #46)*

```
garden seed fetch URL [URL ...] [--html PAGE --url URL] [--out DIR] [--sleep SECONDS] [--render]
garden seed apply RECORD.json [...] [--name "Crop 'Variety'"] [--base VARIETY] [--update]
garden seed add URL [URL ...] [same options]              # fetch + apply in one step
garden seed fill [--variety NAME] [--crop CROP] [--all-rows]
garden seed rename OLD NEW
```

- `fetch` reads each page into a record (`data/local/seed_ingest/<site-product>.json`, the page saved beside it) and
  prints what it found and what it did not. It identifies itself honestly, honours `robots.txt`, pauses between pages
  and never works around a site that refuses automated requests: save such a page in your browser and use `--html`.
  `--render` loads pages built by JavaScript in headless Chromium (needs Playwright).
- All offers on a page are captured (sizes, counts, prices, SKUs). Weight-only offers get an estimated seed count,
  labelled as an estimate in the cost's notes. Marketplaces (Amazon etc.) need `--name`.
- `apply` writes to the database, not the workbook (`garden sheet build` makes the workbook from it):
  - `seed_vendors`: one row per vendor, matched by domain;
  - `seed_costs`: one dated row per price option; the same record applied again the same day corrects its rows
    rather than adding new ones;
  - `varieties`: a new row (an existing one only with `--update`): the page's value (the median when several pages
    give numbers) > derived (plants per bag when the page thins wider or closer than the generic crop) > the crop's
    generic profile (its "(variety TBD)" row, or `crop_reference.json`; `--base` chooses) > blank;
  - `provenance`: every value is `researched` (with the page's URL) or `estimated` (derived or inherited, with why).
- **Vendor photos (#27).** `fetch` keeps up to 3 of the vendor's own product photos (the shop's product JSON, else
  JSON-LD's `Product.image`, else `og:image`; none for marketplaces, whose pictures are seller uploads) in
  `data/local/seed_ingest/images/<record>/`, listed in the record with source, vendor, date and "© vendor". A page saved
  with its images (`PAGE_files/`) gives them without a download; otherwise they are downloaded politely (robots.txt of
  the image host, `--sleep`). `--no-images` keeps none. `apply` links them to the variety (`variety_photos`), and the
  report's appendix shows the first as "As sold (vendor)", credited to the vendor. They are the vendor's photos: for
  your own plan, never committed; `garden report build --no-vendor-photos` makes a report you can share.
- `fill` fills blank values from the crop's generic profile and never overwrites one; filled values are `estimated`.
- `rename` renames a variety everywhere: varieties, seed costs, market prices, provenance, local data and plantings.
- To correct the parser's reading, edit the record and `apply` it again with `--update`.
- The parser (`garden/seedpage.py`) is checked against every fixture in `seed_ingest_example/`
  (`tests/test_seedpage.py`): page excerpts holding only what it reads. `tests/live_seed_check.py` (opt-in, needs
  internet) checks the live pages; report a vendor that fails as an issue, with the page saved.
- Shared seed facts are in `data/seeds/`: `vendors.csv`, `costs.csv`, and `records/` (the records without the vendors'
  descriptions), which `garden init` copies into a new garden.
- `scripts/seed_ingest.py fetch` still works for a release or two (it calls `garden seed fetch`); its `apply`, `add`,
  `fill` and `rename` now say which `garden seed` command to use.

### 5.5 `garden crops` — the varieties table *(built)*

```
garden crops list [--enabled] [--missing FIELD]
garden crops show CROP [-v]                        # -v: each value's source
garden crops set CROP FIELD VALUE [--source TEXT]  # records provenance "user"; VALUE "" clears it
garden crops alias CROP ALIAS [--replace]
```

Every Varieties value has a provenance: researched (with its source), estimated (inherited from a generic profile,
unverified; orange italic in the workbook) or user. `list` counts them per variety; `list --missing FIELD` lists the
varieties whose FIELD is blank or still estimated, which is your research to-do list. `set` changes one value and
records "user" with `--source` (a packet, a catalogue page, your notes), the same provenance an edit pulled from the
workbook gets (`sheet pull`). It needs the exact variety name; `show` also takes the start of a name. CROP may also be
a generic crop of `crop_reference.json` (`turnip`, `kale` ...): the value and its source are then written there, for
the varieties that inherit from it later (#41). `alias` writes the garden's `crop_reference.json`: a variety whose
name contains ALIAS (say "Kale 'Lacinato'" for the alias `lacinato`) borrows CROP's planting templates and its values
for blanks. The API is `garden/crops.py` (`list_varieties`, `show_variety`, `set_value`, `add_alias`). What depends
on your site, and the provenance of the generic profiles: docs/site_dependence.md.

### 5.5.1 `garden prices` — what crops sell for *(built, #14)*

```
garden prices list [--missing wholesale|retail|farmers-market] [--sources]
garden prices set VARIETY CHANNEL PRICE [--per-lb N] [--source TEXT]   # provenance "user"; PRICE "" clears it
```

US$ per pound per crop at each kind of market: wholesale (Atlanta terminal market), retail (USDA retail ads) and
farmers market. A farmers-market price marked `*` is a PLACEHOLDER, the average farmers-market/wholesale ratio x
wholesale: an estimate (rule 8). `--missing CHANNEL` lists the crops with no researched price for that market, the
research to-do list. `set` records a price for so many pounds (`--per-lb 3 20` is a 3 lb bag at $20) with its source;
a cleared farmers-market price falls back to the placeholder. The Budget's and the report's harvest values follow.
The API is `garden/prices.py` (`price_table`, `set_price`).

### 5.6 `garden plant` — decide what is in the plan (replaces: the manual Plantings tab edits) *(built)*

```
garden plant enable VARIETY [--window ANCHOR] [--start-method direct|transplant]
                            [--successions N] [--interval DAYS] [--bags N] [--yes]
garden plant disable VARIETY [--yes]
garden plant cleanup [--yes]          # remove un-enabled rows (dry run by default; see 5.6.1)
garden plant list [--enabled|--draft|--status S] [--dates]   # --dates: action, in-bag and harvest dates
garden plant templates [CROP] [--all]
garden plant status PLANTING --set planned|seeded|transplanted|direct-sown|harvesting|done [--date YYYY-MM-DD]
garden plant rollover YEAR [DIR] [--all] [--include-perennials] [--make-default]
```

`plant rollover YEAR` makes the garden for a later year from this one (#14): the same garden.toml answers with the
new year, this garden's shared data with your corrections, and its enabled plantings with anchors moved by the years
between (LSF27 -> LSF28, in planting_id too), status `planned` and no planted dates. Perennials already in their
bags keep growing and are not planted again (`--include-perennials` carries them); `--all` carries the disabled
recommendations too. DIR defaults to `garden_plan_YEAR` beside this garden, which is not changed. Run `garden data
dump` first if the database has changes the text does not (rollover refuses otherwise). API: `garden/rollover.py`.

Also `garden plant list --variety V` and `garden plant status ID --row-type "start indoors" --number N` to pick one row of a pair.

A *window* is an anchor plus a start method in a crop's templates (e.g. `FFF27`, direct). Successions in a window are
spaced by the interval: offset of succession n = offset of the first + (n - 1) x interval; asking for more successions
than the template has repeats the last one further out. A succession is one row or a start-indoors + transplant pair.

`enable` adds the variety's planting rows from the planting templates and marks them `new` (highlighted in the sheet).
Rows for a named variety get their own planting id (`arugulawildrocket|FFF27|-50|direct`) so `pair_check` does not mix
them with the generic crop's rows; the rows go right after the variety's (or its crop's) existing rows. `--yes` takes the
defaults without prompting. The template crop is found from, in order: the variety's own templates; the generic row its
blanks were filled from (recorded in `date_confidence` by seed ingest); the alias list in `data/crops/crop_reference.json`;
a generic crop with the same first word.

`templates` and `enable` use your `garden init` answers in `garden.toml` [growing] (#47); `plant.template_choices()`
gives the same judgement as data. `perennials = no` hides perennial crops from `templates` (`--all` lists them with the
reason; `enable` still adds one you name, with a note). `start_from = starts` marks transplant windows with `*` and
`enable` offers them first; `start_from = seed` prefers direct sowing and flags slips, cuttings, crowns and tubers.
`bag_sizes` never shrinks a planting: each crop is planned in the bag that suits it best, and a size you do not own yet
is flagged as something to buy (the Budget counts it; a full shopping list is #72); `medium = ground` drops that bag advice, since in-ground beds wait on #7.
Unless flags are given it prompts for the window, the number of successions and the interval, showing defaults
(e.g. `successions [3]:`). Existing rows are never duplicated (matched on planting id, planting number and row type).
A variety with no templates uses its generic crop's templates via the alias resolver and says so.
`--bags` pre-commits units; otherwise rows stay at 0 for you to set in the sheet.

`cleanup` and `disable` are dry runs unless `--yes` (`-v` lists every row and the reason it is kept).
In the sheet, `garden sheet build` adds the conditional format `GP_Draft` (light amber) as the first rule on Plantings:
it shows while `status` is `new` and `bags_to_plant` is 0, and goes away when you set bags or change the status.
`build` also drops Plantings rows the database no longer has, so after `cleanup` the tab shows only real rows.

#### 5.6.1 What `cleanup` keeps
It removes rows with 0 growing units **except** rows whose pair partner is enabled, rows you have changed (any input differs
from its planting template, or it has no template), rows with any
status (`planned`, `new`, `seeded`, `transplanted`, `direct-sown`, `harvesting`, `done`) or a `planted_date_actual`. Removed rows'
inputs are kept in the planting templates, so nothing is lost and `enable` can restore them.

### 5.7 `garden sheet` — the workbook you plan in *(built)*

```
garden sheet template WORKBOOK.ods [-o FILE]   # make DATA/templates/workbook.ods from a garden_plan workbook
garden sheet build [-o FILE] [--template FILE] [--force]
garden sheet pull [FILE] [--force] [--dry-run]
garden sheet status [FILE]                     # edits in the file not yet pulled (exit 3 if none)
garden sheet open [FILE]
```

`build` and `template` need LibreOffice and python3-uno; `pull` and `status` do not.

- **template** copies a workbook and clears every input cell. Formulas, charts, layout, conditional formats and the pair
  macro stay; photos are dropped (the report build adds them). The committed `data/templates/workbook.ods` holds no data.
- **build** writes the database into a copy of the template (default output `DATA/local/out/garden_plan_<year>.ods`),
  gives every row the template's newest formula, adds formula rows when there are more rows than the template has
  (and stretches `pair_check` over them), marks inherited/derived estimates orange italic from the provenance table,
  recalculates, and stamps the file with a hash of the database. It refuses to overwrite a built file that has edits
  not yet pulled (`--force` discards them).
- **pull** reads back, by key: Plantings `bags_to_plant`, `status`, `planted_date_actual`, notes and the three overrides;
  every Varieties and Market Prices input (recorded with provenance `user`); Settings values; the Weekly/Budget start
  dates. Rows added or removed in the sheet, Seed vendors/costs and Local data are reported, not pulled. If the database
  changed after the build, `pull` refuses unless `--force`.
- After `build`, use `pull` rather than `scripts/local_data.py capture`: the generated sheet has no Local baseline, so
  the legacy capture step records nothing on its first run. The legacy `build_report.py` works on a generated sheet.

Pair auto-balance runs when the file is opened in LibreOffice with macros enabled (not on hidden/headless loads).

### 5.8 `garden report` and `garden images` *(built)*

```
garden report build [-o DIR] [--photos DIR] [--no-vendor-photos] [--force] [--legacy | --sheet FILE]
garden images fetch [--only TEXT] [--sleep SECONDS] [--folder DIR]
garden images charts [--png] [--only TEXT] [-o DIR]
```

`images fetch` gets three identification photos (young plant, mature plant, edible part) for every variety with a
planting enabled from Wikimedia Commons, open licences only (CC0, public domain, CC BY, CC BY-SA), with their credits,
into `data/local/photos/` (the report looks there; `--folder` for elsewhere). Only missing photos are searched for:
delete a wrong one and run again for the next candidate (the rejected one is remembered); save your own photo as
`seedling`, `plant` or `edible` `.jpg`/`.jpeg`/`.png` in the variety's folder to use it instead. The vendors' own
product photos (#27) come first on the report's variety pages. Look at the results: an image search can return the
wrong species. Commons is searched through its API under Wikimedia's API access policy (an honest User-Agent naming
the project, one request at a time with a pause, `maxlag`, backing off when asked); the wiki's robots.txt, which keeps
crawlers off `/w/`, is for crawling its pages. `images charts` writes the weekly harvest chart of each enabled variety
(the report's own chart, from the database) to `data/local/out/images/`, SVG or `--png`. The API is
`garden/images.py` (`fetch_photos`, `make_charts`). `scripts/fetch_photos.py` is now a wrapper that runs `garden images
fetch`.

`report build` makes the PDF from the database and the Python model (`garden/report`, #56) into
`data/local/out/report/` (`-o DIR`; `-v` lists the sections and their pages): cover, contents, Budget with its
charts, Settings, the variety appendix, Read me, Columns, Plantings and Weekly. It needs Playwright's Chromium,
pypdf and matplotlib; not LibreOffice, and it takes seconds. It stops if the workbook `garden sheet build` made has
edits not yet pulled (`garden sheet pull`, or `--force` to report the database as it is). The Read me and Columns
texts come from the workbook template (`--template`).

`--legacy` runs the old pipeline instead (`scripts/build_report.py`: LibreOffice prints the workbook, rebuilt first
when the database changed); `--sheet FILE` reports any workbook as it is with it. Both are deprecated: they print a warning and are removed one release after the new renderer (#56 phase 6). `images fetch` uses open-licence Wikimedia Commons photos with credits; your own photos override them.

### 5.8.1 `garden shop` — what to buy for the plan *(built, #72)*

```
garden shop [--seeds-only] [-v]
garden config set growing.bags_owned "5:12, 7:4"    # count your bags once
```

What the enabled plantings need for their best harvest, and what is left to buy. Every planting is planned in the bag
size it grows best in (`bag_size_preferred_gal`), never a smaller one to fit the bags you own. **Bags:** per size,
the most in use at once (the Budget's peak), less the ones you own (`growing.bags_owned`), with Settings prices.
**Soil:** cubic feet for the new bags, and the yearly top-up of all bags in use (`soil_topup_fraction`). **Seed:**
seeds to sow per variety (the quantity on Plantings, with the overage on Settings) and the cheapest whole packets
among the seed costs you recorded (`garden seed`; the latest price of each vendor's packet). **Plants to buy:**
transplants with no indoor seed row (bought starts), slips, crowns, tubers, cloves and cuttings, with the date each is
first needed. Anything without a price is counted and listed (`-v`), never guessed. With nothing owned, bags plus soil
equals the Budget's total cost. The API is `garden/model/shopping.py` (`shopping_list(inputs, results, owned)`) and
`garden/shop.py` (`shopping_for_garden(data_folder)`).

### 5.8.2 `garden cal` — the plan in your calendar *(built, #14)*

```
garden cal [-o FILE] [--no-harvest] [--from YYYY-MM-DD]
```

Writes the enabled plantings as an iCalendar file (default `data/local/out/garden_plan_YEAR.ics`) for any calendar
app: an all-day event on each action date (start seed indoors, transplant, sow in the bag, plant slips, crowns,
tubers or cuttings), with bags, quantity and the expected first harvest, and one on the day each harvest should
begin (`--no-harvest` leaves those out). Plantings marked `done` are left out. Each event's UID comes from the
planting's key, so importing a newer file updates the events instead of duplicating them. The API is
`garden/calendar_ics.py` (`calendar_events`, `ics_text`).

### 5.9 `garden save`, `garden doctor` *(built)*

```
garden save [-m MESSAGE] [--init-local] [--no-commit]
garden doctor [--quick] [--fix-link]   # the garden command, Python environment, LibreOffice, report tools, schema versions, data checks
```

`save` runs `garden data dump`, then records it. **A garden made by `garden init` is a git repository of its own**
(#24): `init` runs `git init` in it, writes a `.gitignore` (the database, `out/`, `backup/`, calculated results, fetched
pages and images, `photos/`) and makes a first commit; each `save` is then one commit of the whole garden. With
`[save] push = true` in `garden.toml` it pushes to `[save] remote` (default `origin`) afterwards; a push the remote
refuses is reported (pull first), never forced. `garden init --no-git` or `[save] git = false` turns this off, and
without git `save` archives. `doctor` says whether the garden is a repository, has uncommitted work, or has commits not
yet pushed or not yet pulled (as of the last fetch). If git has no name and email yet, `init` makes the repository and
says how to set them; the first `save` after that commits.

A garden inside the code checkout (the older layout) works as before: `save` commits the changed shared files under
`data/` in this repository (only those paths; anything else you staged is left alone). Your plan (`data/local/plan/`) is gitignored here, so it is versioned on
its own: committed in `data/local/` if that is a git repository (`--init-local` creates it, with a `.gitignore` for the
database, backups and output; push it to a private remote), otherwise archived to
`data/local/backup/plan-YYYYmmdd-HHMMSS.tar.gz`. `--no-commit` dumps and archives only. Exit 3 when there is nothing to save.

`doctor` prints one line per check: `ok`, `WARN` (something will not work; it says what and how to fix it) or `FAIL`
(fix first; exit 4). It fails when garden is not run from a virtualenv, or when the virtualenv was made without
`--system-site-packages` (LibreOffice's `uno` comes from the system Python, python3-uno, and cannot be pip-installed).
It also checks: the Python version, that garden is installed in this environment, the git version tag, LibreOffice and
python3-uno, the report modules and Playwright's Chromium (`--quick` skips the slow ones), the schema version of the
text in `data/` and of the database, whether the text dump matches the database, and `garden data check`.

### 5.9.1 `garden serve` — your garden in the browser *(spike, #25)*

```
garden serve [--port 8765]          # http://127.0.0.1:8765/ ; Ctrl-C stops it
```

A read-only view: **Plan** (enabled steps with their dates), **Shopping list** (as `garden shop`) and **Health** (as
`garden doctor --quick`). It answers on 127.0.0.1 only, so other computers can't reach it, and changes nothing;
change the plan with the other commands and reload. It is built only on the API endpoints (`garden/webview.py`), as
a first step toward the GUI in #25.

### 5.10 Backlog targets *(backlog)*

`garden beds` (in-ground beds: size, cold frames, units in plants or beds; design in #7), `garden prices --region` (placeholders by market region; `garden prices` itself is 5.5.1).


## 6. Life cycle with examples

### 6.1 Coming from the existing workbook
```
garden init --from-ods ~/garden/garden_plan_2027.ods     # runs init, then:
garden data import-ods ~/garden/garden_plan_2027.ods --dry-run
garden data import-ods ~/garden/garden_plan_2027.ods
garden data check
garden data dump && garden save -m "import 2027 plan"
```
Import moves Varieties, Plantings inputs, Settings, Seed vendors/costs and Local data into the database; the workbook is
then only a view. Use `--dry-run` first: it reports row counts per table and anything it could not map.

### 6.2 Day one: a new gardener
```
garden init
#  Creating a garden in /home/you/Documents/garden_plan
#    Plan year [2027]:
#    Postal code []: 30213
#    Frost dates use the 30 % probability date (site.frost_probability): 50 = the median date; 30 = the threshold
#    the Old Farmer's Almanac uses (default); 10 = the most cautious. Change it: garden config set ...
#    Frost-date probability, % (50/30/10) [30]:
#    Postal code 30213: zone 8a, latitude 33.6, last spring frost MM-DD / first fall frost MM-DD (30 %), from station ...
#    Hardiness zone [8a]:
#    ...
cd ~/Documents/garden_plan
garden doctor
```

### 6.3 Add what you bought
```
garden seed add https://www.rareseeds.com/products/arugula-wild-rocket
garden seed add https://www.johnnyseeds.com/vegetables/carrots/early-carrots/napoli-organic-f1-carrot-seed-209G.11.html
garden seed fetch https://www.amazon.com/dp/B07CRSDH11 --name "Good King Henry 'Gaea's Blessing'"
#  blocked by the vendor? save the page in your browser, then:
garden seed fetch --html ~/Downloads/page.html --name "Hakurei F1 turnip"
garden seed fill --dry-run          # which blanks would the generic profile fill?
garden seed fill --yes
garden seed costs list --variety arugula
```

### 6.4 Put varieties in the plan
```
garden plant enable "Arugula 'Wild Rocket'"
#  Window  1) LSF27 (spring)  2) FFF27 (fall)  [1]: 
#  Successions [3]: 
#  Interval days [14]: 10
#  Adding 3 rows (disabled, status "new")
garden plant enable "Turnip 'Hakurei'" --window FFF27 --successions 2 --interval 14 --yes
garden plant list --draft
```

### 6.5 Make the decisions in the spreadsheet
```
garden sheet build
garden sheet open
```
In the Plantings tab the highlighted (`new`) rows are yours to review. Set `bags_to_plant` and adjust notes or overrides.
The highlight clears when you change the row. Then:
```
garden sheet pull --dry-run         # shows each change, keyed by planting
garden sheet pull
garden data check                   # catches half-enabled pairs
```

### 6.4b Tidy up
```
garden plant cleanup                # dry run: lists rows that would be removed and why others are kept
garden plant cleanup --yes
```

### 6.6 Produce the report
```
garden report build -o out/
```

### 6.7 During the season
```
garden plant status "arugula|LSF27|-14|direct" --set seeded --date 2027-03-14
garden plant status "tomato|LSF27|-42|transplant" --set transplanted --row-type transplant
garden seed add https://example.com/new-seed-page      # new purchases
garden sheet build && garden sheet pull                # round trip after edits
garden save -m "mid-March updates"
```
Rows with a status or actual date are protected from cleanup and from template refreshes, and their dates come from your actuals.

### 6.8 Change of climate assumptions
```
garden config set last_spring_frost 04-05
garden config set zone 7b
#  reports every planting whose date moves; apply with --yes
```

### 6.9 End of season and next year
```
garden data dump                       # the text up to date with the database
garden plant rollover 2028 --dry-run   # where the new garden would go
garden plant rollover 2028             # garden_plan_2028 beside this one; this one is unchanged
cd ../garden_plan_2028 && garden plant list --dates && garden sheet build
```
(`garden plant status --all-harvesting --set done` is still backlog.)

### 6.10 Reporting a vendor that does not parse
Save the page, run `garden seed fetch --html page.html --name ...`, and open an issue with the vendor URL and the saved page
(or its JSON). The fix lands as a parser plus a fixture test.

## 7. Mapping from today's workbook and scripts

What each piece of the current setup is for, and which `garden` command takes it over. *Built* means the command
exists now (0.13.0); *planned* means the legacy way is still the way.

### 7.1 Workbook tabs

| Tab | What it is for | Where it lives with `garden` | Status |
|---|---|---|---|
| Read me, Columns | Help text: how to use the workbook, one line per column | Kept in the workbook template (`data/templates/workbook.ods`); `sheet build` updates the status line | built |
| Settings | Plan dates (NOW/LSF/FFF anchors), winter stalls, bag sizes and prices, soil, month table | `settings` table (`data/local/plan/settings.csv`); edit in the sheet, `sheet pull` | built; `garden config` planned |
| Local data (+ hidden Local baseline) | Your own values that a rebuild must not overwrite, with their source | `local_data` table and per-value `provenance` (researched / estimated / user); the database is the record, so nothing is overwritten | built; legacy capture/apply still runs inside the report build |
| Varieties | One row per crop or variety: the facts (depths, spacing, days, yields) | `varieties` table (`data/crops/varieties.csv`, committed) + provenance; edit in the sheet and `sheet pull` | built; `garden crops` planned |
| Market Prices | Wholesale / retail / farmers-market prices per crop; placeholders are formulas | `market_prices` table (`data/crops/market_prices.csv`) | built; `garden prices` (5.5.1) |
| Seed vendors, Seed costs | Where seed comes from and dated price observations | `seed_vendors`, `seed_costs` (`data/seeds/`) | tables built; `garden seed` planned (use `seed_ingest.py`) |
| Plantings | Every planting: when, how (seed / starts / pair), how many bags, status | `plantings` (your plan, `data/local/plan/`) from `planting_templates` (`data/templates/`); `plant enable / cleanup / status`, `sheet pull` | built |
| Weekly, Budget | Computed views: work per week, costs, yield, value, charts | Formulas in the template; `sheet build` recalculates them; the start dates in Weekly A5 / Budget A32 are in `sheet_inputs` | built |
| Plant images | Per-variety harvest charts and photos for the report | `garden images fetch` (photos), `garden images charts`; the report draws its own | built |

### 7.2 Legacy scripts

| Script | What it does | `garden` command | Status |
|---|---|---|---|
| `build_report.py` | Runs the whole pipeline: workbook stages, images, PDF | `garden report build` | built (`report build` runs it on the workbook `sheet build` makes) |
| `print_setup.py`, `build_front.py`, `build_appendix.py`, `stamp_pages.py` | Print areas and workbook PDF; cover and contents; per-variety appendix; page numbers | internals of `garden report build` | built (run by `build_report.py`) |
| `fetch_photos.py`, `make_images.py`, `insert_images.py` | Wikimedia photos; harvest charts; place them in the workbook | `garden images fetch / charts` | built: `fetch_photos.py` is a wrapper for `garden images fetch`; `make_images.py` and `insert_images.py` remain legacy report stages (`--legacy`) until it is retired (#56 phase 6) |
| `seed_ingest.py fetch / apply / add / fill / rename` | Vendor product pages to Varieties, Seed vendors and Seed costs rows | `garden seed ...` | planned (issue #6) |
| `local_data.py setup / capture / apply` | Protects your edits across rebuilds; status columns; pair macro | `garden data` + `garden sheet pull` | built. On a generated sheet use `sheet pull`, not `capture` |
| `add_market_prices.py`, `add_fm_placeholder.py` | Steps that shaped the workbook (prices, placeholder prices); `add_plantings.py`, `apply_changes.py`, `split_varieties.py` were removed (2026-12-07): their result is in the template | Their result is the imported data and the template (`garden data import-ods`, `garden sheet template`) | built (the two price steps still run in `build_report.py`, idempotent) |
| `gp_common.py` | Shared UNO and layout helpers for the scripts | `garden/uno_session.py`, `garden/sheet.py` | built for `garden`; scripts keep their own |
| Manual edits on the Plantings tab | Adding and removing planting rows by hand | `garden plant enable / disable / cleanup` | built |

The scripts stay where they are. Thin wrappers (old script names that call `garden`) come once `garden seed`,
`garden report` and `garden images` exist (issue #2).

## 8. Open questions
- Status values: `seeded` = sown indoors (start-indoors row), `transplanted` and `direct-sown` = in the bag or bed.
  The old `in ground` is read as one of those three by row type (import, pull) and refused by `plant status --set`.
- Growing units: `bags_to_plant` becomes `units` with a unit type (bag, bed, row). A bag holds a number of plants that
  depends on the crop and the bag size (today's `plants_per_bag`). Beds and rows have dimensions (bed: length x width;
  row: length, with a row spacing), not a plant capacity: how many plants fit comes from each crop's spacing
  (`spacing_in`, `thin_to_in`), so a 4 x 8 ft bed holds far fewer cabbages than tatsoi.
- How in-ground beds, cold frames and season extension modify the dates (backlog).
- Which crop values are zone-dependent and how zone profiles override them (backlog).
- Spreadsheet generator: decided to offer both. Either way the result is the same .ods workbook you plan in and
  `garden sheet pull` reads back; odfpy writes the file without running LibreOffice. LibreOffice/UNO stays (it
  recalculates while building, so the file opens with current numbers, and it runs the report build); odfpy is the
  option for machines without LibreOffice (the file recalculates when opened). The PDF report still needs LibreOffice.
