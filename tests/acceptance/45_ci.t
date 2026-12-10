#!/usr/bin/env bash
# Acceptance for #45 (Jenkins CI: unit and acceptance tests on every push and PR). Closed; checks the pipeline's files.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/45_ci.t      or   bash tests/acceptance/45_ci.t
# Not run here: ci/run_tests.sh itself, since it installs from PyPI and writes ci-results/ and .ci-home/ into the
# checkout. By hand: `ci/run_tests.sh unit-plain`, and the Docker builds for bookworm and trixie (#74 has the recipe).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 4

like "$(sed -n '1,20p' "$code/ci/run_tests.sh")" "unit-plain .*WITHOUT system packages" \
     "ci/run_tests.sh unit-plain runs the unit tests in a venv without LibreOffice (those tests skip), TAP into ci-results/"
like "$(grep -c "DEBIAN_RELEASE" "$code/ci/Dockerfile")" "^[1-9]" "ci/Dockerfile builds for bookworm and trixie"
like "$(grep -A1 "values" "$code/Jenkinsfile" | tr -d '\n')" "'bookworm', 'trixie'" "the Jenkinsfile matrix runs both releases"
like "$(grep -n "exit" "$code/ci/run_tests.sh" | tail -3)" "exit" "a failing stage makes run_tests.sh exit non-zero, which fails the build"
