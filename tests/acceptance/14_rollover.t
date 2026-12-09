#!/usr/bin/env bash
# Acceptance for #14's `garden plant rollover` (PR #87): next year's garden from this one, anchors a year on, your
# corrections kept, perennials left in their bags, this garden unchanged.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME.
#   prove tests/acceptance/14_rollover.t      or   bash tests/acceptance/14_rollover.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
first_beets() { g plant list --dates | grep -m1 "^Beets"; }

g init "$tmp/garden" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/garden" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
g data dump >/dev/null
fingerprint() { cat data/local/plan/*.csv | md5sum; }
before=$(fingerprint)

plan 11

like "$(g --dry-run plant rollover 2028)" "Would make the 2028 garden in $tmp/garden_plan_2028" \
     "--dry-run says where the new garden would go"
ok $([ ! -e "$tmp/garden_plan_2028" ]; echo $?) "--dry-run makes nothing"

out=$(g plant rollover 2028 -y)
like "$out" "Made the 2028 garden in $tmp/garden_plan_2028 from the 2027 plan: [0-9]+ planting row\(s\) carried" \
     "without --dry-run it makes the 2028 garden"
is "$(fingerprint)" "$before" "this garden is unchanged"
like "$(first_beets)" "beets\|NOW26\|0\|direct" "this garden's Beets are on NOW26"

cd "$tmp/garden_plan_2028" || exit 1
like "$(cat garden.toml)" "year = 2028" "the new garden's plan year is 2028"
like "$(first_beets)" "beets\|NOW27\|0\|direct" "anchors a year on: Beets on NOW27"
is "$(g plant list | grep -c 'Asparagus crowns')" 0 "perennials are left in their bags, not replanted"
cd "$tmp/garden" || exit 1

# ---------------------------------------------------------------- corrections carried; the dump guard (#14 Q1 open)
g seed rename "Arugula 'Wild Rocket'" "Arugula 'Wild Rocket' (Baker Creek)" -y >/dev/null
like "$(g plant rollover 2029 "$tmp/garden-2029" -y --all)" "run \`garden data dump\` first" \
     "with the text behind the database, it asks for a dump first (meanwhile; #14 Q1 asks whether it should dump itself)"
g data dump >/dev/null
g plant rollover 2029 "$tmp/garden-2029" -y --all >/dev/null
is "$(grep -c "Wild Rocket' (Baker Creek)" "$tmp/garden-2029/data/crops/varieties.csv")" 1 "your corrections are kept"
like "$(cd "$tmp/garden-2029" && g plant list --dates | grep '^Beets' | cut -d, -f4 | tr '\n' ' ')" "beets\|LSF29\|-28\|direct" \
     "--all carries the disabled recommendations too, two years on"
# Unit tests (not repeated here): python3 -m unittest tests.unit.test_rollover
