#!/usr/bin/env bash
# Acceptance for #52 (the CLI's logic as API endpoints), PR #78: the data, plant and sheet commands now call importable
# functions (dataops, plant, sheet) that return data and raise GardenError. Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) on the 2027 fixture and on a fresh 2028 garden, in a throwaway HOME; never
# your own garden. The commands must behave as before the move; the functions must not prompt or print.
#   prove tests/acceptance/52_api_endpoints.t      or   bash tests/acceptance/52_api_endpoints.t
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
kale="Kale 'Dwarf Siberian'"

plan 13

# #52's boxes.
TODO="#145: the audit table moved to the API readiness audit"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_api_ready 2>&1 | tail -1)" "^OK" "every row of the audit table says ready"
TODO=""
like "$(cd "$code" && "$python" -m unittest tests.unit.test_api_endpoints 2>&1 | tail -1)" "^OK" "python3 -m unittest tests.unit.test_api_endpoints"
TODO="#92: SaveApiTest comes with the save endpoint"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_workspace_git.SaveApiTest 2>&1 | tail -1)" "^OK" "and tests.unit.test_workspace_git.SaveApiTest"
TODO=""
is "$(grep -nE '^[^#]*\b(input|print)\(' "$code"/garden/dataops.py "$code"/garden/plant.py "$code"/garden/sheet.py "$code"/garden/workspace.py)" "" \
   "no endpoint calls input() or prints; prompts happen only in the command modules"

# The data commands, through dataops: as before.
like "$(g -y data import-ods "$fixture")" "^Wrote .*garden\.sqlite\." "data import-ods writes the database"
g data dump -q >/dev/null
rm -f data/local/garden.sqlite
g -y -q data load >/dev/null
is "$(g data sql 'SELECT count(*) FROM plantings' | tail -1)" 239 "data dump then data load gives the same 239 plantings"
like "$(g data sql 'DELETE FROM plantings'; echo "exit $?")" "attempt to write a readonly database.*exit [1-9]|attempt to write a readonly database" \
     "data sql stays read-only"
like "$(g data migrate)" "^Schema is current \(v[0-9]+\)\. Nothing to migrate\.$" "data migrate: nothing to do on a current schema"

# The plant commands, through plant: as before.
like "$(g plant enable "$kale" -y)" "Adding 1 row\(s\)" "plant enable adds the variety's rows"
first=$(g plant list --variety "$kale" | sed -n 2p | cut -d, -f4)
g plant bags "$first" 1 -y >/dev/null
like "$(g plant status "$first" --set seeded --date 2026-12-20 -y)" "status new -> seeded, planted 2026-12-20" "plant status records progress"
like "$(g plant disable "$kale" -y; g plant list --variety "$kale" | sed -n 2p)" ",$first,0,seeded,2026-12-20" \
     "plant disable sets 0 bags, keeping the status"

# The sheet commands, through sheet: as before, with the plan's own year (#32).
like "$(g sheet status)" "No workbook at .*garden_plan_2027\.ods\. Run .garden sheet build.\." "sheet status without a workbook says what to do"
g init "$tmp/g2028" --non-interactive --no-default --no-link --year 2028 >/dev/null
built=$(cd "$tmp/g2028" && g sheet build)
if printf '%s' "$built" | grep -q "soffice not found\|cannot import 'uno'"; then
    skip "sheet build needs LibreOffice on this version"
else
    is "$("$python" -c 'import sys; from garden import odsread; print(odsread.read_ods(sys.argv[1], sheets=["Read me"])["Read me"][0][0][0])' \
          "$tmp/g2028/data/local/out/garden_plan_2028.ods" 2>&1 | cut -d' ' -f1-4)" "2028 Grow-Bag Garden Plan" \
       "sheet build writes the plan's own year (#32), through sheet.build_workbook"
fi
