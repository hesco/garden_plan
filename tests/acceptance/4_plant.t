#!/usr/bin/env bash
# Acceptance for #4 (garden plant: enable, cleanup, templates). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/4_plant.t      or   bash tests/acceptance/4_plant.t
# By hand: the draft highlight (new rows amber until edited) in the workbook.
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

kale="Kale 'Dwarf Siberian'"

plan 8

like "$(g plant templates | head -1)" "^[A-Z].* row\(s\): " "planting templates, one per crop, keep the planting and succession research"
enabled=$(g plant enable "$kale" -y)
like "$enabled" "using the templates of 'Kale \(variety TBD\)'" "a variety without templates falls back to its crop's, and says so"
like "$enabled" "Adding 1 row\(s\) \(bags 0, status \"new\"\)" "enable adds rows with status new and 0 bags"
like "$(g plant enable "$kale" -y)" "Nothing to add: these plantings are already in the plan" "and never duplicates (a re-run is idempotent)"
cleanup=$(g plant cleanup)
like "$cleanup" "kept \(enabled: [0-9]+, pair partner is enabled: [0-9]+, status new: 1\)" \
     "cleanup keeps enabled rows, a pair's partner, and rows with a status"
like "$cleanup" "^Dry run" "as a dry run by default"
g plant cleanup -y >/dev/null
is "$(g plant list | grep -c "Dwarf Siberian")" 1 "the new row survives the cleanup"
like "$(g plant cleanup)" "^0 row\(s\) would be removed" "and a second cleanup has nothing to do"
