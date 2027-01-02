#!/usr/bin/env bash
# Acceptance for #119 (hungry gaps). Dates are as of 2026-12-09 (--date), so the output doesn't move with the calendar.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/119_hungry_gaps.t      or   bash tests/acceptance/119_hungry_gaps.t
# By hand: the "Hungry gaps" panel under the Budget page's harvest charts (garden report build).
# The serve form that enables a candidate is #102's.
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

plan 10

gaps=$(g plant gaps --date 2026-12-09)
like "$(printf '%s\n' "$gaps" | head -1)" "^Hungry gaps: 13 week\(s\) with no enabled food crop" "gaps from the model: the same count as the Budget's 13 on the fixture"
like "$gaps" "^2026-11-30 to 2027-02-28 \(13 weeks, nothing to eat\)" "merged into runs"
like "$gaps" "^  - Arugula \(variety TBD\) \(direct sow #2\): sow or plant by 2026-12-12; harvest 2027-02-23 to 2027-03-16" \
     "candidates per gap, with the sowing date that makes it work"
like "$gaps" "its date, 2026-11-28, has passed: next year's plan" "and whether that date has already passed"
like "$(g plant gaps --date 2026-12-09 --target-lb-per-week 2)" "[0-9]+ bag\(s\) to cover the need on its own" "the bags it would need for a target"
like "$gaps" "^  nothing in your templates harvests in 12 of these weeks: 2026-11-30 to 2027-02-15" "a gap left uncovered is said plainly"
like "$gaps" "garden learn about" "with a pointer to garden learn about"
like "$gaps" "^      garden plant bags 'arugula\|NOW26\|14\|direct' 1 --number 2" "each candidate gives the command that enables it"
like "$(printf '%s\n' "$gaps" | head -1)" "Pounds are estimates at one bag\." "estimates are marked"
TODO="#101 (after PR #105): GET /gaps"
like "$("$python" -c 'from garden import api; print(sorted(path for _, path in api.ROUTES))' 2>&1)" "/gaps" \
     "an importable function returns the gaps as data (garden.plant_gaps.gaps_for_garden); GET /gaps in the API"
