#!/usr/bin/env bash
# Acceptance for #122 (hydroponic and soilless growing). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/122_hydroponics.t      or   bash tests/acceptance/122_hydroponics.t
# By hand: yields per plant for each medium marked as estimates; aquaponics' fish planned separately.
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

plan 5
shop_before=$(g shop)
TODO="#122: hydroponic and soilless growing (after #98, #7)"

like "$(g spaces types --medium hydroponic)" "Kratky" "space types with a medium; stock hydroponic types with plant sites and provenance"
like "$(g spaces add "tower" --type "vertical tower" -y; g plant enable "Lettuce (leaf, variety TBD)" --amount 12 --unit plants --space tower -y)" "12 plants" \
     "plantings in plant sites, with a capacity check by week"
like "$(g shop)" "nutrient" "garden shop: medium, nutrient, net pots and pump power for water spaces, not soil, as estimates"
like "$(g plant list --feeding)" "EC" "feeding: EC/pH targets and solution changes as a feeding schedule"
TODO=""
is "$(g shop)" "$shop_before" "unchanged: a soil garden sees no change in any number"
