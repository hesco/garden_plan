#!/usr/bin/env bash
# Acceptance for #354: what the plan feeds and when (GET /plan, GET /gaps), and the window's By week page.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0354_plan_by_week.t      or   bash tests/acceptance/0354_plan_by_week.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
mkdir -p "$HOME"

port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd "$HOME" && PYTHONPATH="$code" exec python3 "$code/desktop/launcher/garden_desktop.py" "$port" >"$tmp/serve.log" 2>&1) &
server=$!
trap 'kill $server 2>/dev/null; rm -rf "$tmp"' EXIT
for attempt in $(seq 1 50); do
    curl -sf -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 0.2
done

api() {
    local method=$1 path=$2 body=${3:-}
    if [ -n "$body" ]; then
        curl -s -X "$method" -H "Content-Type: application/json" -d "$body" "http://127.0.0.1:$port/api/v1$path"
    else
        curl -s -X "$method" "http://127.0.0.1:$port/api/v1$path"
    fi
}

field() {
    python3 -c 'import json, sys; data = json.load(sys.stdin); print(eval(sys.argv[1], {"d": data}))' "$1"
}


plan 6

api POST /gardens/sample '{"kind": "four-season"}' >/dev/null

plan_shape=$(api GET /plan | field 'bool(d["plantings"]) and any(p.get("first_harvest_date") for p in d["plantings"]) and all(k in d["weeks"][0] for k in ("harvest_lb", "perennial_lb", "annual_lb", "bags_in_use")) and "summary" in d["budget"]')
is "$plan_shape" "True" \
   "GET /api/v1/plan returns the calculated dates per planting, the harvest by week (perennials and annuals apart, bags in use) and the budget: the numbers behind the report's cover chart (#274)"

gaps_shape=$(api GET /gaps | field 'bool(d["runs"]) and all(k in d["runs"][0] for k in ("first_week", "weeks", "kind", "candidates"))')
is "$gaps_shape" "True" \
   "GET /api/v1/gaps returns the hungry and lean weeks with the plantings that would fill them, as garden plant gaps"

marked=$(api GET /plan | field '"harvest_lb" in d["estimates"]["week_fields"] and "zone 8b" in d["estimates"]["origin"] and any(p["estimated"] for p in d["plantings"])')
is "$marked" "True" \
   "Estimates are marked as estimates in the JSON, as the report marks them (rule 8)"

described=$(api GET /openapi.json | field '"/api/v1/plan" in d["paths"] and "/api/v1/gaps" in d["paths"]')
unit=$(cd "$code" && python3 -m unittest tests.unit.test_plan_by_week_api 2>&1 | tail -1)
is "$described $unit" "True OK" \
   "Each route is in /api/v1/openapi.json, with a test"

page=$(curl -s "http://127.0.0.1:$port/weeks" | grep -o "harvest, lb per week\|nothing to eat\|Every pound here is an estimate\|Hungry weeks" | sort -u | tr '\n' ' ')
is "$page" "Every pound here is an estimate Hungry weeks harvest, lb per week nothing to eat " \
   "The window's By week page draws a bar for each week's harvest, marks the weeks with nothing, says the pounds are estimates, and lists the hungry weeks with what would fill them"
# By eye: the By week page, after the Plan page in the menu: the chart has its title, both axes and a legend; the
# hungry weeks are shaded red (@hesco, in chat, 2026-12-21 14:35: "the real chart, with the scales and legends and titles").

centered=$(grep -c "^\.weeks-chart svg { display: block;.*margin: 0 auto; }" "$code/garden/webview.py")
is "$centered" "1" \
   "The By week chart sits centered in its frame, however wide the window (@hesco, in chat, 2026-12-22 20:08)"
# By hand: widen the window past the chart's 960 pixels; the chart stays in the middle.
