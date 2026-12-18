#!/usr/bin/env bash
# Acceptance for #98 (growing spaces). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/98_growing_spaces.t      or   bash tests/acceptance/98_growing_spaces.t
# The commands and options here follow the ticket's wording; the real ones may differ once built.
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

plan 7
TODO="#98: growing spaces"

like "$(g spaces types)" "galvanized" "garden spaces types lists ready-made types, each default with provenance"
like "$(g spaces add "east bed" --type "galvanized raised bed 4x8" --depth 18 --sun full --moisture moist -y)" "east bed" \
     "garden spaces add makes a space from a type; set and remove (after asking, if no planting uses it) change it"
like "$(g spaces add "cloth bags" --type "cloth grow bag 10 gal" --count 20 --filled 12 -y; g spaces list)" "cloth bags.*20" \
     "bags owned are spaces: one record with a count and a filled count, replacing growing.bags_owned"
like "$(g spaces add "north strip" --type "cloth grow bag 10 gal" --sun shade -y; g plant templates "Tomato (indeterminate, variety TBD)" --space "north strip")" "sun" \
     "plant templates warns when a crop needs more sun than the space has"
like "$(g plant templates "Sunchoke (variety TBD)" --space "east bed")" "barrier" \
     "a spreading crop warns without an impervious bottom or root barrier; climbing crops prefer a trellis"
is "$(g data sql "SELECT count(*) FROM sqlite_master WHERE name IN ('growing_spaces', 'growing_space_types')" | tail -1)" 2 \
   "new tables growing_spaces and growing_space_types, dumped to text"
like "$(g spaces add "back yard" --type "double-dug in-ground bed" -y)" "after #7" "containers only to start: beds and in-ground spaces come after #7's units"
