#!/usr/bin/env bash
# Acceptance for #102 (data-entry forms in `garden serve`), step 1 (PR #115). Runs the real `garden` command
# (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden. The server runs
# on a spare port and is stopped at the end.
#   prove tests/acceptance/102_forms.t      or   bash tests/acceptance/102_forms.t
# The forms only call the JSON API (#101), so this sends the same requests they send and checks the pages carry the
# forms. By hand, in a browser (the PR's recipe): choosing a variety loads its windows, Preview then Add to plan,
# Save on a row's progress, Disable asks first, and the Add seeds page shows the record before Apply.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v curl >/dev/null || { echo "1..0 # SKIP needs curl"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
saved_page="$here/../../seed_ingest_example/rareseeds-com-mizuna-early.html"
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
base="http://127.0.0.1:$port"
api="$base/api/v1"
"$GARDEN" serve --port "$port" >"$tmp/serve.log" 2>&1 &
server=$!
for attempt in $(seq 1 50); do
    curl -s -o /dev/null "$base/" && break
    sleep 0.2
done

json="Content-Type: application/json"
send() { curl -s -X "$1" -H "$json" -d "$3" "$api/$2"; }                     # send METHOD ROUTE BODY
field() { "$python" -c 'import json, sys; data = json.load(sys.stdin); print(eval(sys.argv[1]))' "$1"; }   # field EXPRESSION, on stdin's JSON
kale="Kale 'Dwarf Siberian'"
today=$(date +%F)

plan 15

# Plan: pick a variety and a window, set bags, enable; disable.
plan_page=$(curl -s "$base/")
like "$plan_page" "Add to the plan" "the Plan page has the form to add a variety"
is "$(curl -s "$api/windows/$(printf '%s' "$kale" | sed "s/ /%20/g")" | field '"\n".join(window["label"] for window in data["windows"])')" \
   "$(g plant templates "$kale" | grep -E '^[*]? ?[A-Z]+[0-9]+ \(' | sed 's/^\* //; s/   (default.*//')" \
   "its windows are the same choices as garden plant templates"
TODO="#47's template_choices (PR #68) in the windows route: why a window is left out"
g config set growing.perennials no >/dev/null
like "$(curl -s "$api/windows/Asparagus%20crowns")" '"reasons"' "a window left out says why"
g config set growing.perennials yes >/dev/null
TODO=""
is "$(send POST plantings/enable "{\"variety\": \"$kale\", \"window\": \"LSF27\", \"bags\": 1}" | field 'data["applied"], len(data["added"])')" \
   "(False, 4)" "Preview lists the rows it would add"
send POST plantings/enable "{\"variety\": \"$kale\", \"window\": \"LSF27\", \"bags\": 1, \"confirm\": true}" >/dev/null
is "$(g plant list --enabled | grep -c "Dwarf Siberian")" 4 "Add to plan enables them with the bags set (plant list sees them)"

# Progress: a status with today's date.
like "$plan_page" "<select>" "each planting has a progress choice"
first=$(g plant list --enabled | grep "Dwarf Siberian" | head -1 | cut -d, -f4)
is "$(send PATCH "plantings/$(printf '%s' "$first" | sed 's/|/%7C/g')" "{\"status\": \"seeded\", \"date\": \"$today\"}" | field 'data["status"], data["date"]')" \
   "('seeded', '$today')" "Save records seeded with today's date"
like "$(g plant list --enabled | grep -F "$first" | head -1)" ",seeded,$today" "and plant list shows it"

is "$(send POST plantings/disable "{\"variety\": \"$kale\", \"confirm\": true}" >/dev/null; g plant list --enabled | grep -c "Dwarf Siberian")" 0 \
   "Disable sets the variety's rows to 0 bags"

# Seeds: a saved page, read and shown before it's applied (rule 7: no scraping disguised as a browser).
is "$(curl -s -o /dev/null -w '%{http_code}' "$base/seeds")" 200 "the Add seeds page is there"
"$python" -c 'import json, sys; print(json.dumps({"url": sys.argv[1], "html": open(sys.argv[2]).read()}))' \
    https://www.rareseeds.com/products/mizuna-early "$saved_page" > "$tmp/read.json"
read_back=$(curl -s -X POST -H "$json" --data @"$tmp/read.json" "$api/seeds/read")
is "$(printf '%s' "$read_back" | field 'data["record_file"], data["suggested_name"]')" "('rareseeds-com-mizuna-early.json', \"Mizuna 'Early'\")" \
   "a saved page is read into a record, shown before it's applied"
is "$(send POST seeds/apply '{"record_file": "rareseeds-com-mizuna-early.json"}' | field 'data["applied"]')" False "Preview first"
is "$(send POST seeds/apply '{"record_file": "../../garden.toml"}' | field 'data["error"]')" \
   "record_file must be a record's file name, as /seeds/read returned it" "a record_file outside the records is refused"

TODO="#102 step 2: crops, prices and save forms"
is "$(curl -s -o /dev/null -w '%{http_code}' "$base/crops") $(curl -s -o /dev/null -w '%{http_code}' -X POST -H "$json" -d '{}' "$api/save")" "200 200" \
   "crops and prices edited with a source (provenance user); a Save button runs garden save"
TODO=""

like "$(cd "$code" && "$python" -m unittest tests.unit.test_forms 2>&1 | tail -1)" "^OK" \
     "every form goes through the JSON API, and vendor text never goes into a page as HTML (tests.unit.test_forms)"
