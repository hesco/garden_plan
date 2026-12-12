#!/usr/bin/env bash
# Acceptance for #100 (soil tests and feeding schedules). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/100_soil_feeding.t      or   bash tests/acceptance/100_soil_feeding.t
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

plan 3
TODO="#100: soil tests and feeding (after #98)"

like "$(g spaces test "east bed" --date 2027-03-01 --ph 6.4 -y; g spaces show "east bed")" "2027-03-01.*6\.4" \
     "garden spaces test records a dated soil test, keeping its history"
like "$(g plant feeding)" "^20[0-9][0-9]-[0-9][0-9]-[0-9][0-9] .*(feed|amend)" \
     "feeding and amendment actions by week, from researched needs with provenance; garden cal includes them"
like "$(g shop)" "[Aa]mendment|[Ff]ertili[sz]er" "garden shop lists the amendments and fertiliser the schedule needs"
