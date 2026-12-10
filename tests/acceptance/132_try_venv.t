#!/usr/bin/env bash
# Acceptance for #132 (the try shell sees your venv's packages). Closed; offline parts only.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/132_try_venv.t      or   bash tests/acceptance/132_try_venv.t
# By hand (#133's recipe): in a try shell, `garden report build` works with your Playwright, and
# `python3 -c 'import garden; print(garden.__file__)'` is under the try's code/.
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

try="$code/scripts/garden-try"
[ -x "$try" ] || { echo "1..0 # SKIP no scripts/garden-try in $code"; exit 0; }

plan 3

like "$(grep -c "GARDEN_TRY_YOUR_VENV\|\.pth" "$try")" "^[1-9]" "garden-try links the try's venv to your venv's packages with a .pth file"
like "$("$try" --help)" "packages of the venv you\s*$|the packages of the venv you run it from" "(the help says so)"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_garden_try 2>&1 | tail -1)" "^OK" \
     "python3 -m unittest tests.unit.test_garden_try (the try's packages first, then yours, then Debian's; no venv: as before)"
