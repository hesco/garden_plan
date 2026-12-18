#!/usr/bin/env bash
# Acceptance for #124 (sun readings near the solstices and equinoxes). Not built yet: every line is TODO.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/124_sun_readings.t      or   bash tests/acceptance/124_sun_readings.t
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

plan 6
TODO="#124: sun readings (after #98)"

like "$(g space sun-dates --year 2027)" "2027-06-21" "the four dates are computed, each opening a measuring window"
like "$(g space list --date 2026-12-15)" "measure the sun on: .*winter solstice window" \
     "reminders where you already look: space list, plant list, serve, and garden cal"
like "$(g space sun patio --hours 4 --note "sun from 1 pm" --date 2026-12-20 -y)" "winter solstice" \
     "entering a reading: the point is taken from the date, stored with provenance user"
like "$(g space list --date 2026-12-15)" "sunrise .* sunset" "the reminder gives that day's sunrise and sunset for your latitude"
like "$(g plant templates "Tomato (indeterminate, variety TBD)" --space patio)" "from your reading on 2026-12-20" \
     "sun warnings use the readings once they exist"
like "$(g config set space.sun_recheck yearly)" "Saved" "readings persist across seasons; a yearly re-check is optional"
