#!/usr/bin/env bash
# Acceptance for #504: Log… on every row of the Plan page, for anything that happened to that planting or variety.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0504_log_any_entry.t      or   bash tests/acceptance/0504_log_any_entry.t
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

api POST /gardens/sample '{"kind": "perennial-only"}' >/dev/null
planting='sunchoke|NOW26|0|tuber'
page=$(curl -s "http://127.0.0.1:$port/")

rows=$(echo "$page" | grep -o "<tr class='step-[a-z-]*' data-planting-id=" | wc -l)
buttons=$(echo "$page" | grep -o "onclick='openLog(this)'>Log[^<]*</button>" | wc -l)
is "$buttons" "$rows" \
   "Every row has Log… (Log it… while its own step is past and not logged yet), whatever its state"

codes=$(echo "$page" | grep -o "data-planting-id='sunchoke|NOW26|0|tuber'[^>]*data-planting-code='s[0-9]\{4\}' data-variety-code='s[0-9]\{4\}'" | wc -l)
fills=$(echo "$page" | grep -c 'if (names.includes("planting")) values.planting = loggingRow.dataset.plantingId;')
is "$([ "$codes" -ge 1 ] && echo yes) $fills" "yes 1" \
   "The pop-over names the row's planting and variety, with their codes, and fills them into the entry"

offered=$(api GET "/journal/groups?for=planting" | field '" ".join(sorted(k for g in d for k in g["kinds"]))')
case " $offered " in *" air-temp "*|*" rain "*|*" sun "*|*" soil-test "*) weather=offered ;; *) weather=none ;; esac
case " $offered " in *" pest "*) pest=offered ;; *) pest=missing ;; esac
is "$weather $pest" "none offered" \
   "Its Group and What selectors (as on the Journal page, #496) offer only the kinds that can name a planting or a variety: no air-temp, rain, sun or soil-test"

opens=$(echo "$page" | grep -c 'const kindWanted = stepWaiting ? loggingRow.dataset.entryType : "harvest";')
fields=$(echo "$page" | grep -c 'detailFields(kind, document.getElementById("log-fields"), \["note", "planting", "variety"\]);')
is "$opens $fields" "1 1" \
   "It opens on the row's own step while that's not logged yet, otherwise on harvest; the chosen kind's fields follow, as on the Journal page"

api POST /journal "{\"entry_type\": \"plant-out\", \"values\": {\"planting\": \"$planting\"}}" >/dev/null
state() { curl -s "http://127.0.0.1:$port/" | grep -o "<tr class='step-[a-z-]*' data-planting-id='$planting'" | sed "s/<tr class='\([^']*\)'.*/\1/"; }
before=$(state)
pest_entry=$(api POST /journal "{\"entry_type\": \"pest\", \"values\": {\"planting\": \"$planting\", \"note\": \"sprayed off the aphids\"}}" | field 'd.get("entry_type") or d["entry"]["entry_type"]')
after=$(state)
is "$pest_entry $before $after" "pest step-logged step-logged" \
   "Recording a care entry (pest, say) from a logged row puts it in the journal against that planting, and leaves the row's state as it was"
