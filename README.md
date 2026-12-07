# garden_plan

Plan a grow-bag (or in-ground) vegetable garden: what to plant, when to start seed, when to transplant, how many bags
and how much soil to buy, what the harvest is worth, week by week. You work in a LibreOffice workbook; the `garden`
command keeps the plan, does the calculations and builds a PDF report.

**Status: alpha.** Built in zone 8b (Fairburn, GA). The planting templates and crop estimates are tuned for zone 8b and
not yet checked elsewhere: telling us what is wrong for your area is exactly the feedback wanted (see *Feedback*).

## Try it

You need: Debian or Ubuntu (other Linux, or macOS, should work but are untested), Python 3.9 or newer and git.
LibreOffice Calc is needed only if you want to plan in the workbook; the PDF report no longer uses it. About 15
minutes.

**1. Install** (once):

```
sudo apt install git python3-venv libreoffice-calc python3-uno python3-pandas python3-odf python3-pypdf python3-matplotlib
git clone https://github.com/hesco/garden_plan.git && cd garden_plan
python3 -m venv --system-site-packages .venv          # --system-site-packages: LibreOffice's python3-uno lives there
. .venv/bin/activate                                  # your prompt starts with (.venv)
pip install -e .
pip install playwright && playwright install chromium # the report prints its pages with Chromium
garden doctor --fix-link                              # puts `garden` on your PATH (~/.local/bin or /usr/local/bin)
```

`garden doctor` then lists what is installed: every line `ok`, or `WARN` with the fix.

**2. Postal-code tables** (once, needs internet, about 60 MB to download, a few minutes):

```
garden site build
garden site lookup 30291        # zone 8a, latitude 33.6, last spring frost 03-23 ... (try your own ZIP code)
```

Without them, `garden init` asks for zone and frost dates instead (defaults: Fairburn, GA).

**3. Make your garden:**

```
garden init --postal 12345      # your ZIP code; answer the questions (Enter keeps the default)
cd ~/Documents/garden_plan      # where it was made (`garden config paths` shows it)
garden doctor                   # 0 failure(s)
```

It prints the plan year and its anchor dates: `NOW26` (today), `LSF27` (last spring frost 2027), `FFF27` (first fall
frost) ... Every planting date is counted from one of these.

**4. Choose what to grow:**

```
garden plant templates                                   # crops with planting templates, and their windows
garden plant templates "Kale (variety TBD)"              # one crop's windows: start indoors, transplant, sow ...
garden plant enable "Kale (variety TBD)" --window LSF27 --bags 2 --yes
garden plant list --enabled --dates                      # what you added, with sowing and harvest dates
```

**5. The workbook and the report:**

```
garden sheet build              # data/local/out/garden_plan_2027.ods (about 10 s)
garden sheet open               # opens it in LibreOffice: plan there, adjust bags, save
garden sheet pull               # reads your edits back
```

`sheet build`, `open` and `pull` need LibreOffice. Without it, plan with `garden plant ...` and read the report.

**6. What to buy, when to do it, and the report:**

```
garden shop                     # bags by the size each crop grows best in (minus the ones you own), soil, seed, plants
garden cal                      # data/local/out/garden_plan_2027.ics: sowings, transplants and harvests, for your calendar app
garden report build             # data/local/out/report/garden_plan_2027_report.pdf (seconds; no LibreOffice)
```

**7. Keep it:** your garden folder is a git repository of its own (`garden init` made it one; `--no-git` if you'd rather
not), and `garden save` writes your plan as text and commits it. Git needs your name and email once: `git config
--global user.name ...` and `user.email`. To back it up, add a private remote and set `garden config set save.push
true`.

**Next year:** `garden plant rollover 2028` makes next year's garden from this one, with your corrections kept; this
one is unchanged.

**Good to know:**
- Changing a frost date moves the plan: `garden config set site.last_spring_frost 04-01` lists the plantings that move
  and asks first. `garden config zone` does the same from your postal code.
- Add a variety from a seed vendor's page: `garden seed add URL` (Usage.md 5.4).
- Every command has `--help`; `Usage.md` describes them all.

## Feedback

Open an issue at https://github.com/hesco/garden_plan/issues and pick a template:
- **Something broke**: what you ran, what it printed, and the output of `garden doctor` and `garden --version`.
- **Wrong for my area**: your postal code (or zone and frost dates), the crop, what the plan said, and what you know
  to be right (a seed packet, your Extension service, your own seasons).

Ideas and questions are welcome as issues too.

## Layout
- the workbook (LibreOffice Calc; not tracked, `garden sheet build` makes it in `data/local/out/`; your own copy may sit here as `garden_plan_2027.ods`, gitignored): Varieties, Plantings, Market Prices, Seed vendors, Seed costs, Settings, Local data, Budget, Weekly and more.
- the report PDF (not tracked; `garden report build` writes it to `data/local/out/report/`): cover, budget and charts, settings, variety summaries, appendices.
- `tests/fixtures/garden_plan_2027.ods` - frozen copy of the 2027 workbook used by the tests.
- `scripts/` - the reproducible pipeline. Start with `scripts/README.txt`.
  - `build_report.py` rebuilds the workbook stages and the PDF report (LibreOffice + python3-uno, pandas, odfpy, pypdf, playwright/chromium).
  - `garden seed` reads seed-vendor product pages into the varieties, seed vendors and seed costs tables (`fetch`, `apply`, `add`, `fill`, `rename`; Usage.md 5.4); `data/crops/crop_reference.json` holds generic crop profiles. `seed_ingest.py` remains as a wrapper.
  - `local_data.py` keeps your own researched/observed values from being overwritten and installs the pair auto-balance macro.
- `seed_ingest_example/` - parser fixtures: excerpts of saved vendor pages and the records they must give, at least one per supported vendor. Seed facts are in `data/seeds/`; your own fetches go to `data/local/seed_ingest/`.

## `garden` command (in progress)
The scripts are being replaced by one `garden` command; the design is in `Usage.md`. Built so far: `garden data`, `garden sheet` and `garden plant`.
It needs only Python 3.9+ (no LibreOffice) and moves the workbook's data into SQLite and sorted, diffable CSV text.

```
sh install.sh                                      # .venv with system site-packages, pip install -e ., the command link
# or by hand:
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

## Running the tests

The tests check that `garden` still reproduces the 2027 workbook, that its commands behave, and that nothing earlier
broke. They use the copy of the workbook in `tests/fixtures/`; they never touch your own garden or workbook.

**One-time setup** (in a terminal, from the top folder of this repository, the one with `README.md` in it):

```
sudo apt install python3-venv libreoffice-calc python3-uno     # Debian/Ubuntu; LibreOffice is optional, see below
python3 -m venv --system-site-packages .venv                   # a private Python environment in .venv/
. .venv/bin/activate                                           # the prompt now starts with (.venv)
pip install -e .                                               # offline: pip install --no-build-isolation -e .
```

**Every time** you open a new terminal, activate the environment again from the repository's top folder, then run:

```
. .venv/bin/activate
python3 -m unittest discover -s tests
```

It takes about a minute and a half with LibreOffice installed (a few seconds without). Dots are printed as tests pass;
the last lines tell you the result:

```
Ran 46 tests in 91.7s

OK                      <- everything passed (the number of tests grows over time)
OK (skipped=6)          <- passed; some tests were skipped, usually because LibreOffice is not installed
FAILED (failures=1)     <- something broke: the lines starting with FAIL: or ERROR: above say which test and why
```

The command also returns an exit status: `echo $?` right after it prints `0` when everything passed.

**Useful variations**

| To | Run |
|---|---|
| see each test's name as it runs | `python3 -m unittest discover -s tests -v` |
| run one file of tests | `python3 -m unittest tests.test_plant` |
| run a single test | `python3 -m unittest tests.test_plant.PlantTest.test_enable_new_variety` |
| stop at the first failure | `python3 -m unittest discover -s tests -f` |
| check the whole PDF report too (several minutes) | `sh tests/acceptance_report.sh` |

**TAP output** (Test Anything Protocol, for tools that read it), with the tap.py package in the environment:

```
pip install tap.py
python3 -m tap discover -s tests
```

It runs the same tests and prints `ok N - ...` / `not ok N - ...` lines instead of dots; tap.py is only needed for
this, not by garden.

`tests/acceptance_report.sh` builds the report from the fixture workbook the old way and the new way and compares them
page by page; it needs LibreOffice and the report tools from `scripts/README.txt`. Its last lines say what differences
are expected.

### Acceptance tests (`tests/acceptance/`)

These run the real `garden` command the way a gardener would, and check what it prints and what it changes. They are
plain bash scripts that report in TAP. Each one works in a throwaway home folder made for the run and deleted
afterwards: it never touches your own garden, your settings or the network.

**One-time setup**, in addition to the setup above:

```
sudo apt install perl          # provides `prove`, the TAP runner; usually already installed on Debian/Ubuntu
garden site build              # optional: the postal-code tables (about 60 MB to download, once; kept in ~/.cache/garden)
```

Without the postal-code tables, the tests that need them are skipped, not failed. LibreOffice is not needed for these
tests.

**Every time**, from the repository's top folder:

```
. .venv/bin/activate           # puts this checkout's `garden` command on PATH
prove tests/acceptance/        # summary; the last line is "Result: PASS" or "Result: FAIL"
prove -v tests/acceptance/     # every test, one line each
```

How to read the output:

| Line | Meaning |
|---|---|
| `ok 5 - init a 2027 garden ...` | passed |
| `not ok 9 - ... # TODO #40: ...` | behaviour issue #40 has not built yet: expected, does not fail the run |
| `ok 1 # SKIP no site tables ...` | not run, and why (here: run `garden site build`) |
| `not ok 12 - ...` (no TODO) | a real failure: the `#` lines under it show what was expected and what came out |

Variations:

| To | Run |
|---|---|
| test another install of garden | `GARDEN=/path/to/venv/bin/garden prove tests/acceptance/` |
| see the raw TAP of one file | `bash tests/acceptance/site_reanchor.t` |
| without `prove` (macOS, Windows Git Bash) | `bash tests/acceptance/site_reanchor.t`; count the `not ok` lines that have no `# TODO` |

`prove` exits 0 when everything passed (TODO and SKIP lines included), so `prove tests/acceptance/ && echo all good`
works in scripts and in CI. If it says `no garden command on PATH`, the virtual environment is not active.
`tests/acceptance/README.md` explains how to write a new test.

### Continuous integration (Jenkins)

`Jenkinsfile` runs the tests on every push and pull request when it is used from a Jenkins **Multibranch Pipeline**
job on this repository; Jenkins reports the result to GitHub. It needs Docker on the agent (the Docker Pipeline
plugin); the TAP plugin is optional. Each build runs on Debian bookworm (Python 3.11) and trixie (Python 3.13), in the
image `ci/Dockerfile` describes. The report acceptance runs nightly on master, or when `RUN_REPORT` is ticked.

All the work is in one script, which runs the same way on your machine:

```sh
ci/run_tests.sh                    # unit-plain unit acceptance; TAP results in ci-results/
ci/run_tests.sh unit-plain         # unit tests in a virtualenv without LibreOffice: those tests skip, the rest run
ci/run_tests.sh report             # the PDF report from the test workbook (minutes)
```

It uses its own home folder (`.ci-home/`) and virtualenvs (`.venv-ci*/`), so it does not touch yours.

**When something goes wrong**

- `No module named garden`: you are not in the repository's top folder, or `pip install -e .` was not run.
- `No module named uno` or many tests *skipped*: LibreOffice's Python bridge is missing. Install `python3-uno`, and make
  sure `.venv` was created with `--system-site-packages` (if not: `rm -rf .venv` and repeat the setup).
  `garden doctor` checks all of this and says what to fix.
- Lines with `ResourceWarning` are notices, not failures; only the final `OK` / `FAILED` line counts.


- The workbook is a binary `.ods`: git cannot show readable diffs of it, and the Local data tab holds hand-entered research, so keep backups.
- Scripts expect to sit together in one folder; run them from `scripts/` with the workbook path `../garden_plan_2027.ods`.
