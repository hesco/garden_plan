#!/usr/bin/env bash
# Acceptance for #479: the Plan page's checked rows, resized, disabled in the plan, or removed from it.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0479_bulk_actions.t      or   bash tests/acceptance/0479_bulk_actions.t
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

plan 9

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page() {
    curl -s "http://127.0.0.1:$port$1"
}
pick() {
    api GET /plantings | python3 -c '
import json, sys
count, method = int(sys.argv[1]), sys.argv[2]
chosen = []
for row in json.load(sys.stdin):
    key = {"planting_id": row["planting_id"], "planting_number": row["planting_number"]}
    if float(row["bags_to_plant"] or 0) > 0 and key not in chosen and method in ("any", row["start_method"]):
        chosen.append(key)
print(json.dumps(chosen[:count]))' "$1" "$2"
}
bags_of() {
    api GET /plantings | python3 -c '
import json, sys
chosen = {(p["planting_id"], p["planting_number"]) for p in json.loads(sys.argv[1])}
print(sorted({float(r["bags_to_plant"] or 0) for r in json.load(sys.stdin) if (r["planting_id"], r["planting_number"]) in chosen}))' "$1"
}

boxes=$(page / | grep -o "id='pick-all'\|class='pick'" | sort -u | tr '\n' ' ')
is "$boxes" "class='pick' id='pick-all' " \
   "Each row of the Plan page's table has a checkbox, and the heading's checkbox checks or clears them all"

offers=$(page / | grep -o "Resize to … bags\|Disable in plan\|Remove from plan\|<button id='bulk-apply' onclick='bulkApply()' disabled>" | sort -u | wc -l)
is "$offers" "4" \
   "An action picker beside the table offers \"Disable in plan\", \"Remove from plan\" and \"Resize to … bags\", with Apply; Apply is off until a row is checked"

pair=$(pick 1 transplant)
api POST /plantings/bulk "{\"action\": \"resize\", \"plantings\": $pair, \"bags\": 4}" >/dev/null
is "$(bags_of "$pair")" "[4.0]" \
   "\"Resize to … bags\" asks for the number of bags, then sets it on every checked planting (a start-indoors row and its transplant together)"

one=$(pick 1 direct)
api POST /plantings/bulk "{\"action\": \"disable\", \"plantings\": $one}" >/dev/null
one_id=$(echo "$one" | field 'd[0]["planting_id"]')
on_page=$(page / | python3 -c '
import html, sys
page = sys.stdin.read()
folded = page.split("<details id=\x27plan-disabled\x27", 1)[-1].split("</details>", 1)[0] if "plan-disabled" in page else ""
print(folded.count("data-planting-id=\x27%s\x27" % html.escape(sys.argv[1])))' "$one_id")
is "$(bags_of "$one") $on_page" "[0.0] 1" \
   "\"Disable in plan\" sets the checked plantings to 0 bags; their rows stay in the plan"

gone=$(pick 1 direct)
removed=$(api POST /plantings/bulk "{\"action\": \"remove\", \"plantings\": $gone}" | field 'bool(d["snapshot"])')
is "$removed $(bags_of "$gone")" "True []" \
   "\"Remove from plan\" takes the checked plantings' rows out of the plan, after asking, keeping a history snapshot first (#356); the crops, varieties and planting windows stay in the database, so the finder adds them back"
# By hand: Remove from plan asks first ("Remove 1 planting(s) from the plan? ..."); test_plant_bulk.py checks the finder still finds it.

old_buttons=$(page / | grep -c "Disable a variety")
is "$old_buttons" "0" \
   "These actions replace the per-variety disable buttons at the bottom of the Plan page"

described=$(api GET /openapi.json | field '"post" in d["paths"]["/api/v1/plantings/bulk"]')
is "$described" "True" \
   "The API does each in one call: POST /api/v1/plantings/bulk with {action, plantings, bags}, in /api/v1/openapi.json, with a test"

said=$(api POST /plantings/bulk "{\"action\": \"resize\", \"plantings\": $(pick 3 any), \"bags\": 2}" | field '(d["plantings"], d["bags"])')
is "$said" "(3, 2.0)" \
   "The page says what changed (\"3 plantings resized to 4 bags\"), and the plan's dates and By week update"
# By hand: the page says "3 planting(s) resized to 2 bag(s); undo from History (...)" and reloads with the new dates.

notice=$(page / | grep -c 'noticeAfterReload(done.snapshot ? snapshotNotice(done.snapshot')
link=$(page / | grep -c 'link: {href: "/history", text: "See History"}')
is "$notice $link" "1 1" \
   "When an action keeps a snapshot, the page says so after it reloads, with a link to the History page (@hesco, in chat, 2026-12-21 16:53)"
# By hand: resize a planting; after the reload, "... A snapshot of the plan as it was (…) is in History. See History".
