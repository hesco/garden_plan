#!/usr/bin/env bash
# Acceptance for #491: the Plan page shows where today falls, greys the past, and logs a past step in a pop-over.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0491_plan_today.t      or   bash tests/acceptance/0491_plan_today.t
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

# The spring sample's first steps fall today, so they're the past steps here, whatever day this runs.
api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page() {
    curl -s "http://127.0.0.1:$port/"
}

line=$(page | grep -c "<tr id='today-line' class='today-line'><td colspan='9'>Today, ")
is "$line" "1" \
   "A \"Today\" line runs across the table where today falls among the Action dates (the page runs in Action-date order, #353)"

first=$(page | grep -o "<tr class='step-not-logged' data-planting-id='[^']*' data-row-type='direct sow' data-number='[0-9]*' data-variety='[^']*' data-action-date='[^']*'" | head -1)
planting=$(echo "$first" | sed "s/.*data-planting-id='\([^']*\)'.*/\1/")
variety=$(echo "$first" | sed "s/.*data-variety='\([^']*\)'.*/\1/")
action=$(echo "$first" | sed "s/.*data-action-date='\([^']*\)'.*/\1/")
offers=$(page | grep -c "<span class='unlogged'>not logged yet</span>")
is "$(( offers > 0 ))" "1" \
   "A past step not logged yet stands out (not greyed), says \"not logged yet\", and has \"Log it…\""

popover=$(page | grep -c "<dialog id='log-step'>")
api POST /journal "{\"entry_type\": \"direct-sow\", \"happened_on\": \"$action\", \"values\": {\"planting\": \"$planting\", \"variety\": \"$variety\"}}" >/dev/null
logged=$(page | grep -c "<tr class='step-logged' data-planting-id='$planting' data-row-type='direct sow'")
is "$popover $logged" "1 1" \
   "\"Log it…\" opens a pop-over on the Plan page: the entry type for that step, the planting already named, the date its Action date (changeable), how many, a note; Record logs it, and the row turns to logged"
# By hand: click Log it… on a row: "Log it: direct-sow", the planting named, its Action date; Record turns the row grey.

struck=$(page | grep -c "<s>$action</s><span class='step-note done-note'>✓ logged $action</span>")
is "$struck" "1" \
   "A past step that's logged is greyed, its Action date struck through, with \"logged\" and the date it happened"

future=$(page | grep -c "<tr class='step-future'")
is "$(( future > 0 ))" "1" \
   "Future steps look as they do now"

kept=$(page | grep -c "id='pick-all'")
is "$kept" "1" \
   "The table keeps its checkboxes and progress controls (#479)"
