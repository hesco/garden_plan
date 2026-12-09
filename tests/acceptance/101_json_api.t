#!/usr/bin/env bash
# Acceptance for #101 (a versioned JSON API in `garden serve`), first step (PR #105). Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden. The server
# runs on a spare port and is stopped at the end. Routes of #101's step 2 (plan, seed costs, prices, seeds, varieties
# and prices changes, save) are TODO.
# "It still listens on 127.0.0.1 only" is checked in 25_serve.t.
#   prove tests/acceptance/101_json_api.t      or   bash tests/acceptance/101_json_api.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v curl >/dev/null || { echo "1..0 # SKIP needs curl"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d)
server=""
trap '[ -n "$server" ] && kill "$server" 2>/dev/null; rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

port=$("$python" -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
api="http://127.0.0.1:$port/api/v1"
"$GARDEN" serve --port "$port" >"$tmp/serve.log" 2>&1 &
server=$!
for attempt in $(seq 1 50); do
    curl -s -o /dev/null "$api/doctor" && break
    sleep 0.2
done

json="Content-Type: application/json"
get() { curl -s "$api/$1"; }
send() { curl -s -X "$1" -H "$json" -d "$3" "$api/$2"; }                     # send METHOD ROUTE BODY
status_of() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
field() { "$python" -c 'import json, sys; data = json.load(sys.stdin); print(eval(sys.argv[1]))' "$1"; }   # field EXPRESSION, on stdin's JSON
rocket="Arugula 'Wild Rocket'"
first_rocket="arugulawildrocket|NOW26|0|direct"
second_rocket="arugulawildrocket|NOW26|14|direct"

plan 17

# Reads: the same data the commands print.
steps=$(g plant list --enabled --dates | tail -n +2 | wc -l)
is "$(get 'plantings?enabled=1&dates=1' | field 'len(data)')" "$steps" "GET /plantings?enabled=1&dates=1: the same plantings as plant list --enabled --dates"
shop_total=$(g shop | sed -n 's/.*Total with a researched price: \$//p' | tr -d ,)
is "$(get shop | field 'format(data["total_priced"], ".2f")')" "$shop_total" "GET /shop: garden shop's total"
like "$(get doctor | field '"; ".join(finding["text"] for finding in data)')" "text dump differs from the database" "GET /doctor: garden doctor's findings"
is "$(get varieties | field 'len(data)')" "$(g data sql 'SELECT count(*) FROM varieties' | tail -1)" "GET /varieties: every variety"
TODO="#101 step 2: the plan, seed-cost and price routes"
is "$(status_of "$api/plan") $(status_of "$api/seed-costs") $(status_of "$api/prices")" "200 200 200" "GET /plan, /seed-costs and /prices"
TODO=""

# Changes: a preview first, then confirm: true.
is "$(send POST plantings/enable "{\"variety\": \"$rocket\"}" | field 'data["applied"]')" False "enabling without confirm only previews"
is "$(g plant list | grep -c "Wild Rocket")" 0 "and changes nothing"
is "$(send POST plantings/enable "{\"variety\": \"$rocket\", \"confirm\": true}" | field 'data["applied"]')" True \
   "POST /plantings/enable with confirm: true enables it (plant.enable_plan)"
like "$(g plant list | grep "Wild Rocket" | head -1)" ",$first_rocket,0,new," "a garden plant list run while the server is up sees it, at 0 bags (rule 3)"
is "$(send PATCH "plantings/$(printf '%s' "$first_rocket" | sed 's/|/%7C/g')" '{"status": "done"}' | field 'data["status"], data["rows"][0]["status_before"]')" \
   "('done', 'new')" "PATCH /plantings/{planting_id} sets the status (plant.set_status)"
g plant status "$second_rocket" --set seeded --date 2026-12-01 -y >/dev/null
is "$(get plantings | field "[planting['status'] for planting in data if planting['planting_id'] == '$second_rocket']")" "['seeded']" \
   "and the server sees a change the CLI makes"
TODO="#101 step 2: seeds, varieties, prices and save"
is "$(status_of -X POST -H "$json" -d '{}' "$api/save") $(status_of -X POST -H "$json" -d '{}' "$api/seeds")" "200 200" \
   "POST /save and /seeds; PATCH /varieties/{variety} and /prices/... with provenance user"
TODO=""

# Errors, and safety.
is "$(send POST plantings/enable '{"variety": "No such", "confirm": true}' | field 'data["error"]') $(status_of -X POST -H "$json" -d '{"variety": "No such", "confirm": true}' "$api/plantings/enable")" \
   "'No such' is not in varieties. 400" "a GardenError becomes a 4xx with its message in JSON"
is "$(status_of "$api/nope") $(status_of -X POST -H "$json" -d '{}' "$api/shop")" "404 405" "an unknown route is 404; the wrong method 405"
is "$(status_of -X POST -d 'a=1' "$api/plantings/enable") $(status_of -H 'Origin: http://evil.example' -H "$json" -X POST -d '{}' "$api/plantings/enable")" \
   "415 403" "changes from a form post or another site are refused (cross-site request forgery)"

routes=$(get openapi.json | field '" ".join(sorted(data["paths"]))')
like "$routes" "/api/v1/doctor .*/api/v1/plantings/enable .*/api/v1/windows/\{variety\}" "the API is described at /api/v1/openapi.json"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_api 2>&1 | tail -1)" "^OK" "and tests call every route (tests.unit.test_api)"
