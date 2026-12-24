# Contributing to development and testing

[Back to the README](../README.md)

Thank you for helping. Before you start, read the [development principles](dev/principles.md): they're the standing
expectations every change is reviewed against.

## How work flows

1. **A ticket first.** Open an issue with the *Ticket* form: a **User story**, **Steps to reproduce** and
   **Anticipated acceptance tests** (all required). A decision only the maintainer can make goes in its **Questions on
   Design** section, one checkbox per question; the maintainer answers there.
2. **A branch and a pull request** for the ticket. The PR adds or extends `tests/acceptance/NNNN_<topic>.t`, one test line
   per acceptance checkbox (behavior not built yet is marked `TODO`, so it doesn't fail the run).
3. **A test recipe in the PR**, between the `how-to-test` markers of the PR template: how to reproduce the problem on
   master, how to set up a try (`garden dev try N`), each check as a command with the output to expect, and how to
   clean up. PRs opened through the API fill it in with `garden dev recipe`.
4. **Review by running it.** `garden dev try N` makes a throwaway environment for PR N and opens a shell in it.
   `exit` leaves it and keeps it: `garden dev try N` again comes back to it where you left off, so you can go back to
   your own work between checks. `garden dev try --clean` removes it, once you're done with the PR. Your own checkout
   and garden are never touched.

The maintainer merges, tags releases (`git describe --tags` gives the version) and keeps the roadmap, issue #81.

## Running the tests

The tests check that `garden` still reproduces the 2027 workbook, that its commands behave, and that nothing earlier
broke. They use the copy of the workbook in `tests/fixtures/`; they never touch your own garden or workbook.

**One-time setup** (in a terminal, from the top folder of this repository, the one with `README.md` in it):

```
sudo apt install python3-venv                                  # Debian/Ubuntu; LibreOffice (libreoffice-calc python3-uno) is optional, see below
python3 -m venv --system-site-packages .venv                   # a private Python environment in .venv/
. .venv/bin/activate                                           # the prompt now starts with (.venv)
pip install -e .                                               # offline: pip install --no-build-isolation --no-deps -e .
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
| run one file of tests | `python3 -m unittest tests.unit.test_plant` |
| run a single test | `python3 -m unittest tests.unit.test_plant.PlantTest.test_enable_new_variety` |
| stop at the first failure | `python3 -m unittest discover -s tests -f` |
| check the whole PDF report too (several minutes) | `sh tests/acceptance_report.sh` |

**TAP output** (Test Anything Protocol, for tools that read it), with the tap.py package in the environment:

```
pip install tap.py
python3 -m tap discover -s tests
```

It runs the same tests and prints `ok N - ...` / `not ok N - ...` lines instead of dots; tap.py is only needed for
this, not by garden.

`tests/acceptance_report.sh` checks two things on the fixture workbook. It builds the workbook and compares every cell
with the original as LibreOffice recalculates it (needs LibreOffice and python3-uno), and it builds the report and checks
every value against `tests/fixtures/legacy_report_values_2027.json` (needs Chromium and pdftotext). Its last lines say what differences
are expected.

### Acceptance tests (`tests/acceptance/`)

These run the real `garden` command the way a gardener would, and check what it prints and what it changes. They are
plain bash scripts that report in TAP. Each one works in a throwaway home folder made for the run and deleted
afterwards: it never touches your own garden, your settings or the network.

**One-time setup**, in addition to the setup above:

```
sudo apt install perl          # provides `prove`, the TAP runner; usually already installed on Debian/Ubuntu
garden site build              # optional: the postal-code tables (about 60 MB to download, once; kept in ~/.cache/garden)
sudo apt install python3-icalendar
```

`python3-icalendar` is a second program that reads garden's calendar files, so a test of the calendar doesn't rest on
garden's own code alone (0475; @hesco, in chat, 2026-12-24 10:55). It also gives you the `icalendar` command, which
prints the events of an `.ics` file.

Without the postal-code tables or python3-icalendar, the tests that need them are skipped, not failed. LibreOffice is not needed for these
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
| `not ok 9 - ... # TODO #40: ...` | behavior issue #40 has not built yet: expected, does not fail the run |
| `ok 1 # SKIP no site tables ...` | not run, and why (here: run `garden site build`) |
| `not ok 12 - ...` (no TODO) | a real failure: the `#` lines under it show what was expected and what came out |

Variations:

| To | Run |
|---|---|
| test another install of garden | `GARDEN=/path/to/venv/bin/garden prove tests/acceptance/` |
| see the raw TAP of one file | `bash tests/acceptance/0214_site_reanchor.t` |
| without `prove` (macOS, Windows Git Bash) | `bash tests/acceptance/0214_site_reanchor.t`; count the `not ok` lines that have no `# TODO` |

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
ci/run_tests.sh coverage           # both suites again, measured: ci-results/coverage/ (#253)
```

It uses its own home folder (`.ci-home/`) and virtualenvs (`.venv-ci*/`), so it does not touch yours.

### Code coverage (#253)

Coverage shows which lines and branches of `garden/` the tests run, and which none do. It needs coverage.py:
`sudo apt install python3-coverage`. Then run either of these:

```sh
ci/run_tests.sh coverage                                       # the CI virtualenv; results in ci-results/coverage/
ci/coverage.sh --python .venv/bin/python --out /tmp/coverage   # your own virtualenv, any folder for the results
ci/coverage.sh --python .venv/bin/python --out /tmp/c --acceptance --tests tests/acceptance/0154_garden_log.t
```

Results:
- `report.txt`: each module's statements, branches and percentage;
- `total.txt`: the one number;
- `html/index.html`: each file with the lines no test reached marked.

The acceptance tests run `garden` in separate processes from bash. A wrapper around `prove` would measure nothing of
garden, so `ci/coverage.sh` puts a one-line `.pth` file into the virtualenv's site-packages for the length of the
run. With `COVERAGE_PROCESS_START` pointing at `.coveragerc`, every Python process that virtualenv starts measures
itself into its own data file, and the files are combined at the end. The file is removed when the run ends, and the
script refuses to touch a Python that isn't a virtualenv's. A normal test run is unchanged. Jenkins runs the coverage
stage on trixie and archives the results with the rest.

It fails fast: first one unit test module and one acceptance test run under coverage, in seconds, and the full suites
start only if garden was measured in both kinds of process. The report counts this checkout's `garden/` only: some
acceptance tests run garden from a throwaway clone, and those copies are left out.

**When something goes wrong**

- `No module named garden`: you are not in the repository's top folder, or `pip install -e .` was not run.
- `No module named uno` or many tests *skipped*: LibreOffice's Python bridge is missing. Install `python3-uno`, and make
  sure `.venv` was created with `--system-site-packages` (if not: `rm -rf .venv` and repeat the setup).
  `garden doctor` checks all of this and says what to fix.
- Lines with `ResourceWarning` are notices, not failures; only the final `OK` / `FAILED` line counts.


## Changing the database schema

The database's schema has a version (`garden/schema.py`, `SCHEMA_VERSION`). A change to it is a migration, and **every
migration ships with its revert** (the maintainer, 2026-12-12):

1. Raise `SCHEMA_VERSION` and change the column lists.
2. Add `MIGRATIONS[N]`: the SQL that takes a database from version N-1 to N.
3. Add `REVERTS[N]`: the SQL that takes it from N back to N-1. A revert drops what the migration added, data
   included, so `garden data migrate --to N-1` backs up first and asks.
4. The tests take every version down and up again (`tests/unit/test_migrations.py`): each revert must change the
   schema, and migrating back up must give the same tables and columns as before. A migration without a revert, or a
   revert that doesn't undo it, fails the tests.
5. Text dumps carry their version in `manifest.json`; `garden data load` accepts older text that only lacks columns.

`garden data migrate` takes a garden's database up to the code's version; `garden data migrate --to N` takes it to
version N, down as well as up, for going back to an older garden. Reverting a released schema is for that, and for
testing; in a garden you care about, the backup it makes is the safer way back. A tool built for this (Sqitch, with
deploy, revert and verify scripts per change) is in the backlog: #230.

## Good to know

- **The Usage pages are generated** (#172). `docs/app/Usage.md`, `docs/app/Usage.options.md` and `docs/app/Usage.garden.<target>.md`
  begin with garden's own `--help`, written in by `garden docs rebuild`; the narrative comes from a template per page
  in `docs/app/templates/`. To change a page, edit its template, or the command's help in its module (`HELP`, the
  docstring, `add_arguments`), then run `garden docs rebuild`. `garden docs rebuild --check` (in
  `tests/acceptance/0172_usage_pages.t`) fails when a page is out of date.

- The workbook is a binary `.ods`: git cannot show readable diffs of it, and the Local data tab holds hand-entered research, so keep backups.
