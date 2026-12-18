#!/usr/bin/env bash
# Acceptance for #60 (Victory Seed: price options have no size). Reads the saved page offline (--html, --no-images): nothing is fetched.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/60_victory_seed.t      or   bash tests/acceptance/60_victory_seed.t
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

examples="$code/seed_ingest_example"
plan 3

victory=$(g seed fetch --html "$examples/victoryseeds-com-texas-early-grano-502-prr-onion.html" --url https://victoryseeds.com/products/texas-early-grano-502-prr-onion --no-images)
like "$victory" "4 price option\(s\): \[\('Packet', 3\.45\), \('1/4 ounce', 5\.45\), \('1 ounce', 9\.45\), \('4 ounces', 18\.45\)\]" \
     "offers all named after the product take the sizes listed on the page, in order: Packet, 1/4 ounce, 1 ounce, 4 ounces"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_seedpage.VictorySeedPageTest tests.unit.test_seedpage.SeedPageTest.test_listed_sizes_need_the_same_count 2>&1 | tail -1)" "^OK" \
     "when the page lists a different number of sizes than offers, nothing is guessed"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_seedpage 2>&1 | tail -1)" "^OK" "python3 -m unittest tests.unit.test_seedpage"
