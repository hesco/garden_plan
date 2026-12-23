#!/usr/bin/env bash
# Acceptance for #352: the window's first run, its sample gardens, and the gardens routes behind it.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0352_first_run_gardens.t      or   bash tests/acceptance/0352_first_run_gardens.t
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

plan 11

first=$(curl -s "http://127.0.0.1:$port/shop" | grep -o "<title>[^<]*</title>\|Try out a sample garden</h2>\|Make your own garden</h2>" | tr '\n' ' ')
is "$first" "<title>Welcome to garden-plan · garden</title> Try out a sample garden</h2> Make your own garden</h2> " \
   "On a first run, with no garden yet, the window opens on the Gardens page: start from a sample garden, or make your own (@hesco, 2026-12-21 01:06)"

sample=$(api POST /gardens/sample '{"kind": "four-season"}' | field 'd["name"], d["plantings"] > 0')
enabled=$(api GET "/plantings?enabled=1" | field 'len(d) > 0')
is "$sample $enabled" "('Sample: four-season', True) True" \
   "Starting from a sample garden makes it, with its plantings, and the window shows it; it never becomes the default"

listed=$(api GET /gardens | field '[(g["display_name"], g["shown"], g["default"]) for g in d]')
is "$listed" "[('Sample: four-season', True, False)]" \
   "GET /api/v1/gardens lists your gardens (name, folder, which is the default, which the window shows), as garden gardens list"

frost=$(api GET "/gardens/questions?site.postal_code=66044" | field '"site.last_spring_frost" in [q["key"] for q in d] and all("default" in q for q in d)')
is "$frost" "True" \
   "GET /api/v1/gardens/questions returns init's questions with their suggested defaults (from a postal code: zone, frost dates)"

made=$(api POST /gardens '{"answers": {"plan.year": "2027"}}' | field 'd["name"], d["year"]')
again=$(api POST /gardens '{}' | field '"already a garden" in d["error"]')
is "$made $again" "('My garden', 2027) True" \
   "POST /api/v1/gardens makes a garden from the answers, as garden gardens init, and returns it; a problem is a 4xx with its message"

api POST /gardens/sample_four-season/open '{}' >/dev/null
opened=$(api GET /gardens | field 'sorted((g["display_name"], g["shown"], g["default"]) for g in d)')
is "$opened" "[('My garden', False, True), ('Sample: four-season', True, False)]" \
   "POST /api/v1/gardens/{name}/open makes it the garden the window works on (the default only with default: true)"

described=$(api GET /openapi.json | field 'all("/api/v1" + p in d["paths"] for p in ("/gardens", "/gardens/samples", "/gardens/questions", "/gardens/sample", "/gardens/{name}/open"))')
unit=$(cd "$code" && python3 -m unittest tests.unit.test_window_gardens 2>&1 | tail -1)
is "$described $unit" "True OK" \
   "Each route is in /api/v1/openapi.json, with a test"

refused=$(cd "$tmp" && HOME="$tmp/empty" XDG_CONFIG_HOME="$tmp/empty/.config" PYTHONPATH="$code" python3 -c '
from garden import api, window_gardens
print(api.handle("GET", "/api/v1/plantings", None, {}, {}, window=window_gardens.WindowGarden(None)))')
like "$refused" "400.*no garden is open yet.*Gardens page" \
     "Before any garden exists, a route that needs one says where to make one, instead of failing (rule 9)"

gardens_page=$(curl -s "http://127.0.0.1:$port/gardens")
selector=$(echo "$gardens_page" | grep -o "<select id='sample-kind'" | wc -l)
choices=$(echo "$gardens_page" | grep -o "<option value='[a-z-]*' data-purpose=" | wc -l)
buttons=$(echo "$gardens_page" | grep -o "startSample(&quot;" | wc -l)
samples="$selector $choices $buttons"
is "$samples" "1 6 0" \
   "The samples are chosen from a selector, each with what it harvests, rather than a collection of buttons (@hesco, in chat, 2026-12-21 20:52)"

invitation=$(echo "$gardens_page" | grep -c "Try it out, throw it away. These sample gardens are intended as tools for learning the application. When you are ready, you can make a real garden to plan what you have in mind this year for the back yard, or the back forty.")
labelled=$(echo "$gardens_page" | grep -c "id='sample-start'[^>]*>Try out a sample garden</button>")
is "$invitation $labelled" "1 1" \
   "The button reads Try out a sample garden, and the samples are offered as tools for learning, to throw away (@hesco, in chat, 2026-12-22 19:05)"

guarded=$(grep -c "if (button.disabled) return;" "$code/garden/webview.py")
is "$guarded" "1" \
   "Pressing the button again while a sample is being planted does nothing: it is disabled until the sample opens or fails (@hesco, in chat, 2026-12-22 19:05)"
