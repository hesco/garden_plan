#!/usr/bin/env bash
# Acceptance for #554: whole bags from any source; one Harvests column, start over end.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0554_plan_bags_harvests.t      or   bash tests/acceptance/0554_plan_bags_harvests.t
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

api POST /gardens/sample '{"kind": "spring"}' >/dev/null

plan 5

radishes=$(api GET /plan | python3 -c '
import json, sys
print([row["planting_id"] for row in json.load(sys.stdin)["plantings"] if row["planting_id"].startswith("radish")][0])')
api PATCH "/plantings/bokchoy%7CNOW26%7C0%7Cdirect/bags" '{"bags": 7.0}' >/dev/null
api POST /plantings/bags "{\"plantings\": [{\"planting_id\": \"$radishes\", \"bags\": 3.0}]}" >/dev/null
stored=$(api GET /plan | RADISHES="$radishes" python3 -c '
import json, os, sys
plan = json.load(sys.stdin)
wanted = {"bokchoy|NOW26|0|direct", os.environ["RADISHES"]}
print(sorted({repr(row["bags_to_plant"]) for row in plan["plantings"] if row["planting_id"] in wanted}))')
history_line=$(api GET /history | python3 -c '
import json, sys
print([e["subject"] for e in json.load(sys.stdin) if e["subject"].startswith("Bok choy")][0])')
is "$stored | ${history_line##*: }" "['3', '7'] | bags_to_plant 1 → 7" \
   "Bags set from any source (Find a crop, Add to the plan, Add these Plantings to the Plan, garden plant bags, the API) are stored and shown as a whole number when whole: 7, not 7.0 (@hesco, in chat, 2026-12-24 15:01)"

legacy=$(cd "$code" && python3 -m unittest tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_a_plan_already_holding_7_0_shows_7 2>&1 | tail -1)
is "$legacy" "OK" \
   "A plan that already holds 7.0 shows 7"

page=$(curl -s "http://127.0.0.1:$port/")
heading=$(printf '%s' "$page" | grep -c "<th class='harvests'>Harvests</th>")
old=$(printf '%s' "$page" | grep -c "First harvest\|Harvest ends")
two_lines=$(printf '%s' "$page" | grep -cE "<td class='harvests'>[0-9-]{10}<br>[0-9-]{10}</td>")
is "$heading $old $([ "$two_lines" -ge 1 ] && echo lines)" "1 0 lines" \
   "The Plan table has one Harvests column in place of First harvest and Harvest ends: the start date over the end date, two lines, centered in the column (@hesco, in chat, 2026-12-24 15:01)"
# By eye: Plan page, the Harvests column, each row's start date over its end date, centered.

half=$(api PATCH "/plantings/bokchoy%7CNOW26%7C0%7Cdirect/bags" '{"bags": 1.5}' | python3 -c 'import json, sys; print(json.load(sys.stdin).get("error"))')
fields=$(cd "$code" && python3 -m unittest tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_every_bags_field_takes_whole_numbers_only 2>&1 | tail -1)
is "$half | $fields" "bags are whole: 1 or 2, not 1.5 | OK" \
   "Every bags field takes whole numbers only (Find a crop, Add to the plan, Harvest by Week), all made from one definition; half a bag sent by the API or garden plant bags is turned away plainly (@hesco, in chat, 2026-12-24 15:44)"
# By eye: Find a crop, type 1.5 in a bags field: the browser marks it, and Set bags says bags are whole.

layout=$(curl -s "http://127.0.0.1:$port/" | grep -c "</select><br><span class='progress-when'><input type='date'")
one_line=$(cd "$code" && python3 -m unittest tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_progress_is_the_state_over_the_date_and_save_and_dates_stay_on_one_line 2>&1 | tail -1)
is "$([ "$layout" -ge 1 ] && echo stacked) $one_line" "stacked OK" \
   "The Progress column shows the progress state, with the date and Save under it; the Action and In bag dates stay on one line (@hesco, in chat, 2026-12-24 15:53)"
# By eye: the Plan page, each row's progress picker over its date and Save; no date broken over two lines.
