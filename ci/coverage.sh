#!/bin/bash
# Code coverage of the unit and acceptance tests (#253), with coverage.py (Debian: python3-coverage).
#
#   ci/coverage.sh --python VENV/bin/python --out DIR [--unit] [--acceptance] [--tests FILE.t ...]
#
# Runs the chosen suites (both by default) with every Python process measuring itself, then combines the data and
# writes DIR/report.txt (lines and branches per module in garden/), DIR/total.txt (one number) and DIR/html/.
# ci/run_tests.sh coverage calls it with the CI virtualenv; you can too, with your own.
#
# Why a .pth file: the acceptance tests run `garden` in new processes from bash, so `coverage run` around them would
# measure nothing of garden. A line in the virtualenv's site-packages starts coverage in every Python process that
# virtualenv runs, while COVERAGE_PROCESS_START is set (coverage.py's process_startup, in every version Debian ships).
# The line is there only during the run, and only in the virtualenv given: never the system Python.
# The file names coverage.py's own folder before it imports coverage: Python reads a virtualenv's .pth files before it
# adds the system's packages (Debian's /usr/lib/python3/dist-packages, where python3-coverage lives), so an import
# alone fails in every process (#253, found in the first run on @hesco's Debian, 2026-12-14).
#
# It fails fast: before the full suites, one unit test module and one acceptance test run under coverage, and their
# report must show garden measured in both kinds of process. A path or start-up problem stops it in under a minute,
# not after the 20 minutes of the full suites (@hesco, 2026-12-15).
#
# The report counts this checkout's garden/ only. Some acceptance tests run garden from a throwaway clone (another
# folder, sometimes another version); those processes are measured too, but left out of the report (#253).
#
# Exit status: 0 all ran and passed; 1 a suite failed (the report is still written); 2 can't run (no coverage.py, no
# virtualenv, nothing measured in the quick first pass). Off unless asked: nothing here changes a normal test run.
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
python=""
out=""
suites=()
acceptance_tests=()

while [ $# -gt 0 ]; do
    case "$1" in
        --python) python=$2; shift 2 ;;
        --out) out=$2; shift 2 ;;
        --unit) suites+=(unit); shift ;;
        --acceptance) suites+=(acceptance); shift ;;
        --tests) shift; while [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; do acceptance_tests+=("$1"); shift; done ;;
        -h|--help) sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "coverage.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
done
[ ${#suites[@]} -eq 0 ] && suites=(unit acceptance)
[ ${#acceptance_tests[@]} -eq 0 ] && acceptance_tests=("$ROOT"/tests/acceptance/*.t)

if [ -z "$python" ] || [ -z "$out" ]; then
    echo "coverage.sh: needs --python VENV/bin/python and --out DIR (see --help)" >&2
    exit 2
fi
if ! "$python" -c "import coverage" 2>/dev/null; then
    echo "coverage.sh: coverage.py isn't installed for $python." >&2
    echo "  On Debian: sudo apt install python3-coverage (a virtualenv made with --system-site-packages sees it)," >&2
    echo "  or in the virtualenv: $(dirname "$python")/pip install coverage. Then run this again." >&2
    exit 2
fi
if ! "$python" -c "import sys; sys.exit(sys.prefix == sys.base_prefix)"; then
    echo "coverage.sh: $python is not a virtualenv's Python; coverage needs one (it adds a file to its site-packages)." >&2
    exit 2
fi

site_packages=$("$python" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
coverage_folder=$("$python" -c "import coverage, os; print(os.path.dirname(os.path.dirname(coverage.__file__)))")
startup_line="$site_packages/garden-coverage.pth"
garden_command=$(dirname "$python")/garden
[ -x "$garden_command" ] || garden_command=""

stop_measuring() {
    rm -f "$startup_line"
}
trap stop_measuring EXIT

rm -rf "$out"
mkdir -p "$out"
out=$(cd "$out" && pwd)
printf '%s\n%s\n' "$coverage_folder" "import coverage; coverage.process_startup()" > "$startup_line"

export COVERAGE_PROCESS_START="$ROOT/.coveragerc"    # every Python of this virtualenv measures itself ...

# Before any test runs: a fresh Python of this virtualenv starts measuring, and says nothing on its way in. Otherwise
# every test would run with a start-up error in its output, and measure nothing.
check_folder="$out/startup-check"
mkdir -p "$check_folder"
startup_said=$(cd "$check_folder" && COVERAGE_FILE="$check_folder/.coverage" "$python" -c \
    "import coverage, sys; sys.exit(0 if coverage.Coverage.current() is not None else 1)" 2>&1)
startup_status=$?
rm -rf "$check_folder"
if [ "$startup_status" -ne 0 ] || [ -n "$startup_said" ]; then
    echo "coverage.sh: a new Python process of $python doesn't start coverage; nothing was run." >&2
    [ -n "$startup_said" ] && printf '%s\n' "$startup_said" | sed 's/^/  /' >&2
    exit 2
fi

export GARDEN_TEST_COVERAGE=1                        # tests can tell they are being measured (#253 Q2)
SMOKE_UNIT_TESTS="tests.unit.test_config_paths_name"
SMOKE_ACCEPTANCE_TEST="$ROOT/tests/acceptance/0208_config_paths_name.t"

garden_for_tests() {      # the garden command the acceptance tests run: the virtualenv's, or a stand-in for it
    [ -n "$garden_command" ] && return
    garden_command="$out/garden"
    printf '#!/bin/sh\nexec "%s" -m garden "$@"\n' "$python" > "$garden_command"
    chmod +x "$garden_command"
    printf '#!/bin/sh\nexec "%s" "$@"\n' "$python" > "$out/python3"   # tests find garden's Python here;
    chmod +x "$out/python3"                                          # a script, so the virtualenv still applies
}

run_unit() {              # run_unit DATA_FOLDER LOG [MODULE ...]: unit tests under coverage (all of them without MODULE)
    local data=$1 log=$2
    shift 2
    if [ $# -eq 0 ]; then
        set -- discover -s tests
    fi
    (cd "$ROOT" && COVERAGE_FILE="$data/.coverage" "$python" -m unittest "$@") > "$log" 2>&1
}

run_acceptance() {        # run_acceptance DATA_FOLDER LOG FILE.t ...: acceptance tests under coverage
    local data=$1 log=$2
    shift 2
    garden_for_tests
    (cd "$ROOT" && COVERAGE_FILE="$data/.coverage" PATH="$(dirname "$python"):$PATH" GARDEN="$garden_command" \
        prove "$@") > "$log" 2>&1
}

write_report() {          # write_report DATA_FOLDER: combine, then report.txt (and html/ with --html), this checkout's garden/ only
    local data=$1 html=${2:-}
    (cd "$data" && "$python" -m coverage combine --rcfile="$ROOT/.coveragerc" --quiet 2>/dev/null \
        || "$python" -m coverage combine --rcfile="$ROOT/.coveragerc") >/dev/null || return 1
    (cd "$ROOT" && COVERAGE_FILE="$data/.coverage" "$python" -m coverage report --rcfile="$ROOT/.coveragerc" \
        --include="$ROOT/garden/*" > "$data/report.txt") || return 1
    if [ -n "$html" ]; then
        (cd "$ROOT" && COVERAGE_FILE="$data/.coverage" "$python" -m coverage html --rcfile="$ROOT/.coveragerc" \
            --include="$ROOT/garden/*" --directory "$data/html" --quiet 2>/dev/null \
            || "$python" -m coverage html --rcfile="$ROOT/.coveragerc" --include="$ROOT/garden/*" \
               --directory "$data/html") || return 1
    fi
}

measured() {              # measured REPORT MODULE: the module's percentage in a report, or nothing
    grep -E "^garden/$2 " "$1" | awk '{print $NF}' | grep -E '^[1-9][0-9.]*%$'
}

give_up() {
    echo "coverage.sh: $1; the full suites were not run." >&2
    [ -n "${2:-}" ] && [ -f "$2" ] && tail -15 "$2" | sed 's/^/  /' >&2
    exit 2
}

# how long something took, from a count of seconds: "23m 07s" (@hesco, 2026-12-18)
took() {
    printf '%dm %02ds' $(($1 / 60)) $(($1 % 60))
}

# ---------------------------------------------------------------- first, a quick pass: is anything measured at all?
started=$SECONDS
echo "=== coverage: a quick first pass (one unit test module, one acceptance test)"
smoke="$out/quick-pass"
mkdir -p "$smoke/unit" "$smoke/acceptance"

run_unit "$smoke/unit" "$smoke/unit.txt" $SMOKE_UNIT_TESTS || give_up "the quick unit test failed" "$smoke/unit.txt"
write_report "$smoke/unit" || give_up "no report from the quick unit test" "$smoke/unit/report.txt"
[ -n "$(measured "$smoke/unit/report.txt" config_paths.py)" ] \
    || give_up "the unit test ran, but garden/config_paths.py wasn't measured in its process" "$smoke/unit/report.txt"

run_acceptance "$smoke/acceptance" "$smoke/acceptance.txt" "$SMOKE_ACCEPTANCE_TEST" \
    || give_up "the quick acceptance test failed" "$smoke/acceptance.txt"
write_report "$smoke/acceptance" || give_up "no report from the quick acceptance test" "$smoke/acceptance/report.txt"
[ -n "$(measured "$smoke/acceptance/report.txt" cli.py)" ] \
    || give_up "the acceptance test ran, but the garden processes it started weren't measured (garden/cli.py: 0%)" \
               "$smoke/acceptance/report.txt"
echo "    measured in both: garden/config_paths.py $(measured "$smoke/unit/report.txt" config_paths.py) in-process," \
     "garden/cli.py $(measured "$smoke/acceptance/report.txt" cli.py) from the garden command"
echo "    took $(took $((SECONDS - started)))"
rm -rf "$smoke"

# ---------------------------------------------------------------- then the suites asked for
status=0
for suite in "${suites[@]}"; do
    started=$SECONDS
    case "$suite" in
        unit)
            echo "=== coverage: unit tests"
            run_unit "$out" "$out/unit.txt" || status=1
            tail -3 "$out/unit.txt"
            ;;
        acceptance)
            echo "=== coverage: acceptance tests (${#acceptance_tests[@]} files)"
            run_acceptance "$out" "$out/acceptance.txt" "${acceptance_tests[@]}" || status=1
            sed -n '/^Test Summary Report/,$p' "$out/acceptance.txt" | grep -E '^\S+\.t |Failed tests' | sed 's/^/    /'
            tail -2 "$out/acceptance.txt"
            ;;
    esac
    echo "    took $(took $((SECONDS - started)))"
done

stop_measuring
unset COVERAGE_PROCESS_START

if ! write_report "$out" html; then
    echo "coverage.sh: the suites ran, but coverage.py couldn't write the report; see the lines above." >&2
    exit 2
fi
tail -1 "$out/report.txt" | awk '{print $NF}' > "$out/total.txt"
echo "=== coverage: $(cat "$out/total.txt") of garden/ (lines and branches), in $(took $SECONDS); report: $out/report.txt, html: $out/html/index.html"
exit $status
