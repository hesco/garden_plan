#!/usr/bin/env bash
# Acceptance for #353: find a crop or planting by a few letters, and set its bags, from the desktop window.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0353_find_and_bags.t      or   bash tests/acceptance/0353_find_and_bags.t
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

plan 10

api POST /gardens/sample '{"kind": "four-season"}' >/dev/null
kale_code=$(api GET "/find?q=kale&kind=planting&in_plan=1&limit=1" | field 'd[0]["code"]')
best=$(api GET "/find?q=kale&limit=6" | field '[m["in_plan"] for m in d] == sorted([m["in_plan"] for m in d], reverse=True) and all("kale" in (m["name"] + " " + (m.get("variety") or "")).lower() for m in d)')
by_code=$(api GET "/find?q=$kale_code" | field 'd[0]["code"]')
is "$best $by_code" "True $kale_code" \
   "GET /api/v1/find?q= returns varieties and plantings matching a few letters or a short code, best first, as garden find"

set_three=$(api PATCH "/plantings/$kale_code/bags" '{"bags": 3}' | field 'sorted({r["bags_to_plant"] for r in d["rows"]}), any(r.get("first_harvest_date") for r in d["rows"])')
set_zero=$(api PATCH "/plantings/$kale_code/bags" '{"bags": 0}' | field 'sorted({r["bags_to_plant"] for r in d["rows"]})')
is "$set_three $set_zero" "([3.0], True) [0.0]" \
   "PATCH /api/v1/plantings/{planting_id}/bags sets its bags (0 disables it), as garden plant bags, and returns the planting with its new dates"

direct=$(api GET "/plantings?enabled=1" | field 'next((r["species_variety"].split(" — ")[0], r["anchor"]) for r in d if r["start_method"] == "direct")')
variety=$(echo "$direct" | python3 -c 'import ast, sys; print(ast.literal_eval(sys.stdin.read())[0])')
anchor=$(echo "$direct" | python3 -c 'import ast, sys; print(ast.literal_eval(sys.stdin.read())[1])')
added=$(api POST /plantings/enable "{\"variety\": \"$variety\", \"window\": \"$anchor\", \"start_method\": \"direct\", \"bags\": 4, \"confirm\": true}" | field 'd["applied"] and len(d["bags_set"]) > 0')
is "$added" "True" \
   "Adding a planting already in the plan sets its bags to the number given, rather than saying there's nothing to add (@hesco, in chat, 2026-12-21 14:35)"

squash=$(api PATCH "/plantings/summersquash%7CFFF27%7C-95%7Cdirect/bags" '{"bags": 2, "variety": "Summer squash (bush, variety TBD)"}' | field '(d["added"], d["bags"], bool(d["rows"]))')
is "$squash" "(True, 2.0, True)" \
   "Setting bags on a planting the finder lists but the plan doesn't have yet adds it from its planting window, rather than saying there's no such planting (@hesco, in chat, 2026-12-21 16:53)"

in_order=$(curl -s "http://127.0.0.1:$port/" | python3 -c '
import re, sys
rows = re.findall(r"<tr data-planting-id=.[^>]*>.*?</tr>", sys.stdin.read())
dates = [re.findall(r"<td>([^<]*)</td>", row)[3] for row in rows]
print(len(dates) > 5 and dates == sorted(dates))')
is "$in_order" "True" \
   "The Plan page's rows run in the order of their Action dates, earliest first (@hesco, in chat, 2026-12-21 20:14)"

described=$(api GET /openapi.json | field '"/api/v1/find" in d["paths"] and "/api/v1/plantings/{planting_id}/bags" in d["paths"]')
unit=$(cd "$code" && python3 -m unittest tests.unit.test_find_and_bags_api 2>&1 | tail -1)
is "$described $unit" "True OK" \
   "Each route is in /api/v1/openapi.json, with a test"

page=$(curl -s "http://127.0.0.1:$port/" | grep -o "id='find'\|function setBags\|function toggleVarietyPlantings" | sort -u | tr '\n' ' ')
is "$page" "function setBags function toggleVarietyPlantings id='find' " \
   "The Plan page finds a crop as you type: Add for a variety, a bags box and Set bags for a planting"

finder=$(grep -c 'call("GET", "/find?kind=variety&limit=12&q="' "$code/garden/webview.py")
kale_kinds=$(api GET "/find?kind=variety&q=ka" | field 'sorted({match["kind"] for match in d})')
is "$finder $kale_kinds" "1 ['variety']" \
   "Find a crop lists only varieties: Add, the variety's code, its name, and \"in the plan, N bags\" when it is (@hesco, in chat, 2026-12-23 01:31)"

offered=$(api GET "/find/plantings/Kale%20(variety%20TBD)")
words=$(echo "$offered" | field 'all(p["code"] and "|" not in p["words"] for p in d["plantings"]) and "plant out 3 weeks before the last spring frost (2027)" in [p["words"] for p in d["plantings"]] and bool(d["variety_code"])')
indented=$(grep -c "^\.found-plantings { margin: .1rem 0 .6rem 2.4rem;" "$code/garden/webview.py")
is "$words $indented" "True 1" \
   "Add opens, indented under the variety, the plantings recommended for it: a bags box, Set bags, the planting's code, \"for variety\" and the variety's code, and when it's planted in words, never the planting's machine name (@hesco, in chat, 2026-12-23 01:31)"

siberian=$(api GET "/find/plantings/Kale%20'Dwarf%20Siberian'" | field 'd["plantings"][0]["planting_id"]')
encoded=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$siberian")
added=$(api PATCH "/plantings/$encoded/bags" "{\"bags\": 2, \"variety\": \"Kale 'Dwarf Siberian'\"}" | field 'd["added"]')
now_in=$(api GET "/find/plantings/Kale%20'Dwarf%20Siberian'" | field '[(p["in_plan"], bool(p["code"])) for p in d["plantings"]][0]')
folds=$(grep -c 'if (open) { open.remove(); return; }' "$code/garden/webview.py")
is "$added $now_in $folds" "True (True, True) 1" \
   "Set bags on one puts that planting, and so its variety, into the plan; pressing Add again folds the list away (@hesco, in chat, 2026-12-23 01:31)"
# By eye: type "ka" in Find a crop; press Add beside a kale; its plantings open indented, in words; type 2 in one
# and press Enter: it joins the plan; press Add again and the list folds away.
