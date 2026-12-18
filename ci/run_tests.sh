#!/bin/bash
# The tests CI runs (#45), runnable by hand too:  ci/run_tests.sh [STAGE ...]
#
#   unit-plain    unit tests in a virtualenv WITHOUT system packages: LibreOffice tests skip, everything else runs
#   unit          unit tests in a virtualenv WITH system packages (LibreOffice + python3-uno when installed)
#   acceptance    the bash/TAP acceptance tests (tests/acceptance/*.t); TODO lines are expected, not failures
#   docs          the Usage pages (#172): `garden docs rebuild --check` on the checkout (fails when a page is out of
#                 date; built with another Python, a warning), then the pages built afresh for this Python and this
#                 version, into ci-results/docs/ (archived; the checkout is left as it is)
#   coverage      both suites again, measured by coverage.py (#253): ci-results/coverage/ (report.txt, total.txt, html/);
#                 needs python3-coverage (Debian), or coverage in the CI virtualenv; says so and stops without it
#   report        the report acceptance (tests/acceptance_report.sh): a minute or two; needs LibreOffice, pypdf,
#                 matplotlib and Playwright's Chromium
#
# No STAGE: unit-plain unit acceptance docs. Results (TAP) go to ci-results/; the exit status is non-zero if any stage
# failed. Needs python3 (with venv), git (for the version), bash and prove (Perl).
set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
RESULTS="$ROOT/ci-results"
STAGES=("$@")
[ ${#STAGES[@]} -eq 0 ] && STAGES=(unit-plain unit acceptance docs)
PYTHON=${PYTHON:-/usr/bin/python3}
mkdir -p "$RESULTS"
cd "$ROOT" || exit 2

# A private home: LibreOffice, Playwright and garden write there, never into the CI user's own.
export HOME="$ROOT/.ci-home"
export XDG_CONFIG_HOME="$HOME/.config" XDG_CACHE_HOME="$HOME/.cache"
unset GARDEN_HOME
mkdir -p "$HOME"

make_venv() {            # make_venv FOLDER [--system-site-packages]: a virtualenv with garden installed
    local folder=$1 options=${2:-}
    if [ ! -x "$folder/bin/python" ]; then
        "$PYTHON" -m venv $options "$folder" || return 1
    fi
    "$folder/bin/pip" install --quiet --no-build-isolation -e "$ROOT" 2>/dev/null && return 0
    "$folder/bin/pip" install --quiet -e "$ROOT" && return 0
    link_source_offline "$folder"
}

link_source_offline() {  # no network for setuptools: put the source on the venv's path, as an editable install would
    local folder=$1 site_packages
    site_packages=$("$folder/bin/python" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
    echo "# could not pip install garden (offline?): linking the source with a .pth file; no garden script"
    echo "$ROOT" > "$site_packages/garden-source.pth"
}

run_unit_tests() {       # run_unit_tests VENV RESULT_NAME: TAP when tap.py is there, plain unittest otherwise
    local folder=$1 name=$2
    "$folder/bin/python" -c "import tap" 2>/dev/null || "$folder/bin/pip" install --quiet tap.py 2>/dev/null
    if "$folder/bin/python" -c "import tap" 2>/dev/null; then
        "$folder/bin/python" -m tap discover -s tests | tee "$RESULTS/$name.tap"
    else
        echo "# tap.py not available (no network?): plain unittest output" | tee "$RESULTS/$name.txt"
        "$folder/bin/python" -m unittest discover -s tests 2>&1 | tee -a "$RESULTS/$name.txt"
    fi
}

stage_unit_plain() {
    make_venv "$ROOT/.venv-ci-plain" && run_unit_tests "$ROOT/.venv-ci-plain" unit-without-libreoffice
}

stage_unit() {
    make_venv "$ROOT/.venv-ci" --system-site-packages && run_unit_tests "$ROOT/.venv-ci" unit
}

stage_acceptance() {
    make_venv "$ROOT/.venv-ci" --system-site-packages || return 1
    local status=0
    for test_file in tests/acceptance/*.t; do
        GARDEN="$ROOT/.venv-ci/bin/garden" bash "$test_file" > "$RESULTS/acceptance-$(basename "$test_file" .t).tap"
    done
    GARDEN="$ROOT/.venv-ci/bin/garden" prove tests/acceptance/ || status=1
    return $status
}

stage_docs() {
    make_venv "$ROOT/.venv-ci-plain" || return 1
    local python="$ROOT/.venv-ci-plain/bin/python" build="$RESULTS/docs-build" status=0
    "$python" -m garden docs rebuild --check | tee "$RESULTS/docs-check.txt" || status=1

    rm -rf "$build" "$RESULTS/docs" && mkdir -p "$build" "$RESULTS/docs"
    tar cf - --exclude='__pycache__' garden docs .claude README.md .git | (cd "$build" && tar xf -)
    (cd "$build" && "$python" -m garden docs rebuild) | tee "$RESULTS/docs-build.txt" || status=1
    cp "$build"/docs/app/Usage.md "$build"/docs/app/Usage.*.md "$RESULTS/docs/"      # one folder, as in docs/app/ (#184)
    rm -rf "$build"
    return $status
}

stage_coverage() {
    make_venv "$ROOT/.venv-ci" --system-site-packages || return 1
    ci/coverage.sh --python "$ROOT/.venv-ci/bin/python" --out "$RESULTS/coverage"
}

stage_report() {
    make_venv "$ROOT/.venv-ci" --system-site-packages || return 1
    PYTHON="$ROOT/.venv-ci/bin/python" sh tests/acceptance_report.sh tests/fixtures/garden_plan_2027.ods \
        "$RESULTS/report-work" 2>&1 | tee "$RESULTS/report.txt"
}

# how long something took, from a count of seconds: "23m 07s" (@hesco, 2026-12-18)
took() {
    printf '%dm %02ds' $(($1 / 60)) $(($1 % 60))
}

failed=()
for stage in "${STAGES[@]}"; do
    echo "=== $stage"
    stage_started=$SECONDS
    case "$stage" in
        unit-plain) stage_unit_plain ;;
        unit) stage_unit ;;
        acceptance) stage_acceptance ;;
        docs) stage_docs ;;
        coverage) stage_coverage ;;
        report) stage_report ;;
        *) echo "unknown stage: $stage"; exit 2 ;;
    esac || failed+=("$stage")
    echo "=== $stage: took $(took $((SECONDS - stage_started)))"
done

if [ ${#failed[@]} -gt 0 ]; then
    echo "=== FAILED: ${failed[*]} (in all: $(took $SECONDS))"
    exit 1
fi
echo "=== all passed: ${STAGES[*]} (in all: $(took $SECONDS))"
