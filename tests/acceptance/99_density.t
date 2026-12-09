#!/usr/bin/env bash
# Acceptance for #99 (planting density strategies). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/99_density.t      or   bash tests/acceptance/99_density.t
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
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 4
TODO="#99: planting density strategies (after #98)"

like "$(g spaces set "east bed" --strategy hex)" "hex" "a strategy (square, hex, rows) belongs to a space, and a planting may override it"
like "$(g plant enable "Lettuce (leaf, variety TBD)" --amount 32 --unit sq_ft --space "east bed" -y)" "83 plants" \
     "32 sq ft of lettuce at 8 in on a hex grid gives about 83 plants, not 72"
is "$(g data sql "SELECT count(*) FROM pragma_table_info('varieties') WHERE name = 'row_spacing_in'" | tail -1)" 1 \
   "varieties gain a row_spacing_in column, with provenance"
like "$(g plant list --space "east bed")" "estimate" "a relative labour note per strategy, shown as an estimate"
