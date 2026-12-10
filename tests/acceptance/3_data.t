#!/usr/bin/env bash
# Acceptance for #3 (garden data: dump, load, migrate, check, import-ods). Closed; its acceptance derived from what was built (see the ticket's comment).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/3_data.t      or   bash tests/acceptance/3_data.t
# Covered elsewhere: Weekly and Budget numbers of the source workbook, exactly (126_report_values.t; 13_odf_sheet.t).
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

fresh="$tmp/fresh"
g init "$fresh" --non-interactive --no-default --no-link --year 2027 >/dev/null

plan 8

like "$(cd "$fresh" && g -y data import-ods "$fixture")" "^Wrote .*garden\.sqlite\. Next: .garden data check., then .garden data dump.\." \
     "import-ods maps the workbook into the database and says what's next"
is "$(cd "$fresh" && g data sql 'SELECT count(*), count(DISTINCT species_variety || "|" || planting_id || "|" || row_type || "|" || planting_number) FROM plantings' | tail -1)" "239,239" \
   "its 239 plantings, each key (species_variety|planting_id|row_type|planting_number) unique"
like "$(g data check | tail -1)" "^0 error\(s\), [0-9]+ warning\(s\)\.$" "garden data check: no errors on the fixture, warnings listed"
g data dump -q >/dev/null
g plant bags 'beets|NOW26|0|direct' 4 -y >/dev/null
is "$(g data dump --check >/dev/null; echo $?)" 4 "dump --check fails when the dump is stale"
g data dump -q >/dev/null
is "$(g data dump --check >/dev/null; echo $?)" 0 "and passes once dumped"
like "$(g data migrate)" "Schema is current \(v[0-9]+\)\. Nothing to migrate\." "migrate applies schema migrations by version"
is "$(g data sql "SELECT count(*) FROM provenance WHERE provenance NOT IN ('researched', 'estimated', 'user')" | tail -1)" 0 \
   "provenance on crop values: each is researched, estimated or user"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_data 2>&1 | tail -1)" "^OK" \
     "check finds duplicate keys, unmatched pairs, missing varieties, orphan costs, impossible dates (tests.unit.test_data)"
