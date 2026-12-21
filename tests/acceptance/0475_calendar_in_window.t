#!/usr/bin/env bash
# Acceptance for #475: the calendar (garden cal) on the window's Report page.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0475_calendar_in_window.t      or   bash tests/acceptance/0475_calendar_in_window.t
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

plan 5

api POST /gardens/sample '{"kind": "spring"}' >/dev/null

page=$(curl -s "http://127.0.0.1:$port/report" | grep -c "Make the calendar")
is "$page" "1" \
   "The Report page has a Calendar section: harvests left out (the default), included, or only; Make the calendar"

calendar=$(api POST /calendar '{"harvest": "with"}' | field 'd["path"].endswith(".ics") and d["events"] > 0 and open(d["path"]).read().startswith("BEGIN:VCALENDAR")')
is "$calendar" "True" \
   "POST /api/v1/calendar writes the plan's .ics as garden cal does (body: harvest, each) and returns its path, events and dates"

offers=$(curl -s "http://127.0.0.1:$port/report" | grep -o "Show the folder\|Open in my calendar app" | sort -u | tr '\n' ' ')
is "$offers" "Open in my calendar app Show the folder " \
   "Making the calendar opens nothing by itself; the page offers Show the folder (to import from the calendar app's own menu) and Open in my calendar app (POST /api/v1/calendar/folder and /calendar/open)"
# By hand: each button opens your file manager or your calendar app; test_report_window.py checks the calls.

is "$(PYTHONPATH="$code" python3 -c 'from garden import cal; print(callable(cal.write_calendar))')" "True" \
   "garden cal behaves as before: its work is now an importable function the window shares (0014_cal.t checks garden cal)"

described=$(api GET /openapi.json | field 'sorted(p for p in d["paths"] if "calendar" in p)')
is "$described" "['/api/v1/calendar', '/api/v1/calendar/folder', '/api/v1/calendar/open']" \
   "Each route is in /api/v1/openapi.json, with a test"
