#!/usr/bin/env bash
# Acceptance for #496: what happened is chosen in two steps, a group then a kind, as the phone app does.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0496_journal_groups.t      or   bash tests/acceptance/0496_journal_groups.t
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

plan 4

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
page=$(curl -s "http://127.0.0.1:$port/journal")

titles=$(api GET /journal/groups | field '" | ".join(group["title"] for group in d)')
selector=$(echo "$page" | grep -c "<select id='journal-group' onchange='journalGroupChosen()'>")
is "$selector $titles" "1 Everyday | The life of a planting | Care | Measurements | The food | Buying and saving seed | Notes" \
   "Record an entry has a Group selector, Everyday first, then garden's groups in their order (the life of a planting, care, measurements, the food, buying and saving seed, notes)"

everyday=$(api GET /journal/groups | field '" ".join(d[0]["kinds"])')
is "$everyday" "harvest direct-sow seed-start plant-out water note" \
   "Everyday holds the kinds the phone app puts there: harvest, direct-sow, seed-start, plant-out, water, note"

by_name=$(echo "$page" | grep -c "option.textContent = name;")
help_below=$(echo "$page" | grep -c 'journal-help").textContent = kind ? kind.help')
is "$([ "$by_name" -ge 1 ] && echo 1) $help_below" "1 1" \
   "Choosing a group fills What with its kinds only, by name; the chosen kind's help shows under them, and its fields as before"

recorded=$(api POST /journal '{"entry_type": "note", "values": {"note": "from the Notes group"}}' | field 'd["entry"]["entry_type"] if "entry" in d else d.get("entry_type")')
is "$recorded" "note" \
   "Recording an entry works as before, from any group"
