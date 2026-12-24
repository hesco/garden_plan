#!/usr/bin/env bash
# Acceptance for #480: the window's Journal, Glossary and Feedback pages, and their steps in the tour.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0480_journal_glossary_feedback.t      or   bash tests/acceptance/0480_journal_glossary_feedback.t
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

plan 7

api POST /gardens/sample '{"kind": "four-season"}' >/dev/null
page() {
    curl -s "http://127.0.0.1:$port$1"
}

api POST /journal '{"entry_type": "pest", "values": {"product": "aphids on the kale; soap spray"}}' >/dev/null
api POST /journal '{"entry_type": "purchase", "values": {"item": "Napoli carrot seed", "cost": "7.15"}}' >/dev/null
recorded=$(api GET "/journal?limit=2" | field '[e["entry_type"] for e in d]')
listed=$(page /journal | grep -c "Napoli carrot seed")
is "$recorded $listed" "['purchase', 'pest'] 1" \
   "A Journal page records an entry of any of garden log's types (a purchase, plant-out, pest, feed, note, ...), with its date and the details that type asks for, and lists the latest entries, newest first"

warned=$(api POST /journal '{"entry_type": "harvest", "values": {}}' | field 'bool(d["warnings"])')
described=$(api GET /openapi.json | field 'all(p in d["paths"] for p in ("/api/v1/journal/types", "/api/v1/journal", "/api/v1/feedback/open"))')
is "$warned $described" "True True" \
   "GET /api/v1/journal/types, GET /api/v1/journal and POST /api/v1/journal do the same, in /api/v1/openapi.json, with a test; a missing detail is a warning, never a refusal (rule 9)"

terms=$(page /glossary | grep -o "Succession planting\|Direct sow\|Planting window\|Hungry weeks\|Estimate" | sort -u | wc -l)
one_file=$(grep -c "^    (\"" "$code/garden/glossary.py")
is "$terms $(( one_file >= 20 ))" "5 1" \
   "A Glossary page explains the words garden uses (succession, direct sow, transplant, frost dates, planting window, hungry weeks, estimate, ...), one short entry each, all in one file for translation later (#297)"

options=$(page /feedback | grep -o "openFeedback(&quot;\(works\|idea\|bug\|area\|votes\|thanks\)&quot;)" | wc -l)
refused=$(api POST /feedback/open '{"option": "https://example.invalid/"}' | field '"error" in d')
is "$options $refused" "6 True" \
   "A Feedback page offers: it works for me, a new feature, a bug, wrong for my area, the most-voted issues, and ways to say thanks; each opens in the computer's own browser, not in the window"
# By hand: each Feedback button opens GitHub in your browser; test_journal_glossary_feedback.py checks the call.

steps=$(PYTHONPATH="$code" python3 -c 'from garden import tour; print(len(tour.STEPS), [s["page"] for s in tour.STEPS][7:11])')
is "$steps" "12 ['/report', '/journal', '/glossary', '/feedback']" \
   "The tour gains three steps, in @hesco's words, after the report: the journal, the glossary, the feedback options (12 steps in all, with @hesco's first step in two)"

docs_page=$(grep -c "^### Succession planting$" "$code/docs/ag_science/glossary.md")
linked=$(grep -l "glossary.md" "$code/docs/ag_science/README.md" "$code/docs/INDEX.md" "$code/README.md" "$code/docs/app/getting_started.md" | wc -l)
current=$(cd "$code" && python3 -m garden docs rebuild --check 2>&1 | tail -1 | grep -c "^ok ")
is "$docs_page $linked $current" "1 4 1" \
   "The glossary is in docs/ag_science/glossary.md too, made from the same file by garden docs rebuild, and linked from the growing science's index, the library's index, the README and Getting started (@hesco, in chat, 2026-12-21 15:52)"

hunger_terms=$(page /glossary | grep -o "Hunger window\|Hunger threshold" | sort -u | wc -l)
is "$hunger_terms" "2" \
   "The glossary defines hunger window and hunger threshold, the terms Harvest by Week footnotes (@hesco, in chat, 2026-12-23 07:45: \"Lets make sure we add hunger window to the glossary.\")"

