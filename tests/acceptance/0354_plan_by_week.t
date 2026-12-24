#!/usr/bin/env bash
# Acceptance for #354: what the plan feeds and when (GET /plan, GET /gaps), and the window's By week page.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0354_plan_by_week.t      or   bash tests/acceptance/0354_plan_by_week.t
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


plan 36

api POST /gardens/sample '{"kind": "four-season"}' >/dev/null

plan_shape=$(api GET /plan | field 'bool(d["plantings"]) and any(p.get("first_harvest_date") for p in d["plantings"]) and all(k in d["weeks"][0] for k in ("harvest_lb", "perennial_lb", "annual_lb", "bags_in_use")) and "summary" in d["budget"]')
is "$plan_shape" "True" \
   "GET /api/v1/plan returns the calculated dates per planting, the harvest by week (perennials and annuals apart, bags in use) and the budget: the numbers behind the report's cover chart (#274)"

gaps_shape=$(api GET /gaps | field 'bool(d["runs"]) and all(k in d["runs"][0] for k in ("first_week", "weeks", "kind", "candidates"))')
is "$gaps_shape" "True" \
   "GET /api/v1/gaps returns the hungry and lean weeks with the plantings that would fill them, as garden plant gaps"

marked=$(api GET /plan | field '"harvest_lb" in d["estimates"]["week_fields"] and "zone 8b" in d["estimates"]["origin"] and any(p["estimated"] for p in d["plantings"])')
is "$marked" "True" \
   "Estimates are marked as estimates in the JSON, as the report marks them (rule 8)"

described=$(api GET /openapi.json | field '"/api/v1/plan" in d["paths"] and "/api/v1/gaps" in d["paths"]')
unit=$(cd "$code" && python3 -m unittest tests.unit.test_plan_by_week_api 2>&1 | tail -1)
is "$described $unit" "True OK" \
   "Each route is in /api/v1/openapi.json, with a test"

page=$(curl -s "http://127.0.0.1:$port/weeks" | grep -o "harvest, lb per week\|nothing to eat\|Every pound here is an estimate\|Hungry weeks" | sort -u | tr '\n' ' ')
is "$page" "Every pound here is an estimate Hungry weeks harvest, lb per week nothing to eat " \
   "The window's By week page draws a bar for each week's harvest, marks the weeks with nothing, says the pounds are estimates, and lists the hungry weeks with what would fill them"
# By eye: the By week page, after the Plan page in the menu: the chart has its title, both axes and a legend; the
# hungry weeks are shaded red (@hesco, in chat, 2026-12-21 14:35: "the real chart, with the scales and legends and titles").

centered=$(grep -c "^\.weeks-chart svg { display: block;.*margin: 0 auto; }" "$code/garden/webview.py")
is "$centered" "1" \
   "The By week chart sits centered in its frame, however wide the window (@hesco, in chat, 2026-12-22 20:08)"
# By hand: widen the window past the chart's 960 pixels; the chart stays in the middle.

weeks_page=$(curl -s "http://127.0.0.1:$port/weeks")
menu_and_head=$(echo "$weeks_page" | grep -c ">Harvest by Week<")
is "$([ "$menu_and_head" -ge 1 ] && echo yes)" "yes" \
   "The page is called Harvest by Week, in the menu and at its head (@hesco, in chat, 2026-12-23 03:57)"

like "$weeks_page" "Projected Harvest and Bags in Use by Week" \
     "Its chart is titled \"Projected Harvest and Bags in Use by Week\" (@hesco, in chat, 2026-12-23 03:57)"

line_before_gaps=$(echo "$weeks_page" | python3 -c 'import sys; page = sys.stdin.read(); line = page.find("id=\x27hunger-line\x27"); chart = page.find("weeks-chart"); gaps = page.find("<h2>Hungry weeks") if "<h2>Hungry weeks" in page else page.find("No hungry weeks"); print(chart < line < gaps and "half the average harvest week" in page)')
is "$line_before_gaps" "True" \
   "Under the chart, before Hungry weeks, a line says the hunger threshold: the household's weekly need when it's set; otherwise garden's rule, half the average harvest week, with this plan's numbers (@hesco, in chat, 2026-12-23 03:57)"

saved=$(api PATCH /settings/hunger-threshold '{"need_lb_per_week": 4}' | field 'd["source"], d["lean_line_lb"]')
redrawn=$(curl -s "http://127.0.0.1:$port/weeks" | grep -c "has been set in your garden's configuration at 4 lb of produce each week")
cleared=$(api PATCH /settings/hunger-threshold '{"need_lb_per_week": 0}' | field 'd["source"]')
counts=$(grep -c 'const done = working(button, "Recalculating…");' "$code/garden/webview.py")
own_line=$(grep -c "^\.hunger-form { text-align: center; }" "$code/garden/webview.py")
form_apart=$(curl -s "http://127.0.0.1:$port/weeks" | grep -c "</p><p id='hunger-form' class='hunger-form'>")
is "$saved | $redrawn | $cleared | $counts | $own_line $form_apart" "('setting', 4.0) | 1 | formula | 1 | 1 1" \
   "Under that line, on a line of its own, centered, a pounds-a-week box and Set Hunger Threshold: the button counts the seconds while it saves, says it's recalculating, and the page comes back with the chart and Hungry weeks redrawn against the new line; 0 clears it (@hesco, in chat, 2026-12-23 03:57, 04:19)"
# By eye: Garden → Harvest by Week; type 4 in Pounds a week and press Set Hunger Threshold: the button reads
# "Recalculating… 1s", then the page returns with "4 lb a week" and the Hungry weeks measured against it.

data_folder="$HOME/Documents/garden_plans/sample_four-season/data"
report_in_step=$(cd "$code" && python3 - "$data_folder" <<'PY' 2>&1 | tail -1
import sys
from garden import db, model
from garden.model import inputs as plan_inputs
from garden.report import content, render

data_folder = sys.argv[1]
connection = db.connect(data_folder, readonly=True)
report = content.report_content(connection, data_folder)
budget_page = render.budget_html(report)

inputs = plan_inputs.read_inputs(connection)
results = model.calculate_from_inputs(inputs)
chart = content.bags_and_harvest_chart(content.PlanView(inputs, results, connection))

said = "Hunger threshold:" in budget_page and "garden config set growing.need_lb_per_week" in budget_page
print(chart.title, "|", said)
PY
)
is "$report_in_step" "Projected Harvest and Bags in Use by Week | True" \
   "The printed report keeps in step: its chart has the same title, and its Hungry gaps section says the same hunger threshold, with how to set it (@hesco, in chat, 2026-12-23 04:10)"

# The samples enable all their plantings, so these three run on the 2027 fixture, whose plan has plantings at 0 bags.
fixture="$tmp/fixture/data"
mkdir -p "$fixture"
(cd "$code" && python3 -m garden --data-dir "$fixture" data import-ods "$code/tests/fixtures/garden_plan_2027.ods" -y -q)

prefixed=$(cd "$code" && python3 -c '
import sys
from garden import webview
page = webview.weeks_page(sys.argv[1])
import re
print(page.count("<li class=\x27gap-candidate\x27><label><input class=\x27gap-bags\x27 type=\x27number\x27") > 0,
      bool(re.search(r"<span class=\x27gap-bag-size\x27>[0-9.]+g bags</span>", page)),
      "placeholder=\x27bags\x27" not in page and "Add bags</button>" not in page,
      "id=\x27add-all-gap-bags\x27" in page)' "$fixture")
is "$prefixed" "True True True True" \
   "Each planting offered begins \"[  ] 10g bags\": an empty box and the variety's best bag size, with no placeholder and no Add bags button on the line (@hesco, in chat, 2026-12-23 06:55)"

standing=$(cd "$code" && python3 -c '
import sys
from garden import webview
page = webview.weeks_page(sys.argv[1])
print("<span class=\x27gap-standing\x27 hidden></span></summary>" in page,
      ".gap-standing { display: block; text-align: center;" in webview.STYLE)' "$fixture")
is "$standing" "True True" \
   "Until a box changes, a window shows only its headline; after data entry, even collapsed, the line the boxes update sits centered on the next line, just above what collapses (@hesco, in chat, 2026-12-23 06:55)"

all_at_once=$(cd "$code" && python3 - "$fixture" <<'PY'
import sqlite3
import sys

from garden import api, db, plan_by_week

data_folder = sys.argv[1]
offered = []
for run in plan_by_week.gaps_view(data_folder)["runs"]:
    for candidate in run.candidates[:4]:
        if not candidate.too_late and candidate.planting_id not in offered:
            offered.append(candidate.planting_id)

answer = api.set_many_planting_bags(data_folder, {}, {"plantings": [{"planting_id": planting_id, "bags": 2}
                                                                    for planting_id in offered[:3]]})
connection = sqlite3.connect(db.db_path(data_folder))
set_to_two = {row[0] for row in connection.execute("SELECT DISTINCT planting_id FROM plantings WHERE bags_to_plant = 2")}
print(len(answer["set"]), set(offered[:3]) <= set_to_two)
PY
)
is "$all_at_once" "3 True" \
   "Add all these bags sets every offered planting's bags, as recommended or as edited, with one submission: POST /api/v1/plantings/bags, one after another on one connection after one backup, so no two writes meet (@hesco, in chat, 2026-12-23 04:27)"

whole=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags 2>&1 | tail -1)
is "$whole" "OK" \
   "The database stays whole: only the plantings named change, no row is added or lost, no key is doubled, SQLite's integrity and foreign-key checks pass, and a bad value or an unknown planting writes nothing (@hesco, in chat, 2026-12-23 04:27)"
# By eye: on the fixture's Harvest by Week page, each offered planting starts "[  ] 10g bags"; type a number, collapse
# the window: the running total stays under its headline; press Add all these bags: the button counts, then the page returns with those plantings in the plan.

lean=$(cd "$code" && python3 -c '
import sys
from garden import plan_by_week, db
from garden.report import content
from garden.model import inputs as plan_inputs
from garden import model
svg = plan_by_week.harvest_chart_svg(sys.argv[1])
connection = db.connect(sys.argv[1], readonly=True)
inputs = plan_inputs.read_inputs(connection)
chart = content.bags_and_harvest_chart(content.PlanView(inputs, model.calculate_from_inputs(inputs), connection))
print("lean line:" in svg, bool(chart.lean_line_lb), chart.lean_line_label.startswith("lean line:"))' "$fixture")
is "$lean" "True True True" \
   "The chart draws the lean line across the harvest, with a legend entry saying what it is and where its number comes from; the window's chart and the report's alike (@hesco, in chat, 2026-12-23 05:15)"

view_all=$(cd "$code" && python3 -c '
import sys
from garden import api, plan_by_week, webview
page = webview.weeks_page(sys.argv[1])
runs = plan_by_week.gaps_view(sys.argv[1], include_growing=True)["runs"]
widest = max(range(len(runs)), key=lambda index: len(runs[index].candidates))
every = api.get_run_candidates(sys.argv[1], {"path": {"index": str(widest)}}, {})["candidates"]
print(page.count("additional available<sup class=\x27footnote-mark\x27>5</sup> varieties harvest-able in this window</a>") == sum(1 for run in runs if len(run.candidates) > webview.GAP_CANDIDATES_SHOWN), len(every) > 4)' "$fixture")
centered=$(grep -c "^\.gap-view-all { text-align: center;" "$code/garden/webview.py")
is "$view_all $centered" "True True 1" \
   "Under each window of Hungry weeks, a last line, centered: View all available varieties harvest-able in this window; it brings every planting in the plan that harvests then, past the first four (@hesco, in chat, 2026-12-23 05:15)"

add_a_crop=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.ViewAllAndAddACropTest 2>&1 | tail -1)
foot=$(curl -s "http://127.0.0.1:$port/weeks" | grep -c "class='harvest_by_the_week--add_a_crop'")
is "$add_a_crop $foot" "OK 1" \
   "At the foot of the page, in harvest_by_the_week--add_a_crop: Not seeing the varieties you hoped for?, the paragraph, the Find a crop form, and Refresh; a crop added there with a single bag shows on the page after Refresh, and can be disabled later; 0 bags on a planting not in the plan still adds nothing (@hesco, in chat, 2026-12-23 05:15, 05:24)"
# By eye: on the fixture's Harvest by Week page, press a window's "View all…" link: its list grows past four. At the
# foot, find a crop, press Add, type 1 and Enter: "added to the plan with 1 bag(s). Add more, then Refresh."

accordion=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.AccordionAndRunningTotalTest.test_each_window_is_collapsed_with_a_link_to_open_and_one_to_close 2>&1 | tail -1)
is "$accordion" "OK" \
   "Each window of Hungry weeks is collapsed, like an accordion: its heading opens it to the crops harvest-able then, and Collapse this window closes it again (@hesco, in chat, 2026-12-23 06:07)"

counted=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.AccordionAndRunningTotalTest.test_the_link_counts_the_additional_available_plantings tests.unit.test_gap_bags.AccordionAndRunningTotalTest.test_a_footnote_says_what_available_means_and_how_to_add_more 2>&1 | tail -1)
is "$counted" "OK" \
   "Opened, the link reads View N additional available⁵ varieties harvest-able in this window, footnote 5's mark on available (@hesco, in chat, 2026-12-23 19:43), N the plantings past the first four; a footnote at the foot of the page says what available means and how to make more crops available (@hesco, in chat, 2026-12-23 06:07)"

standing=$(cd "$code" && python3 -c '
from garden import webview
script = webview.SCRIPT
start = script.index("function standingPhrase(text) {")
end = script.index("function gapRunStanding(run) {")
print(script[start:script.index("\n}\n", end) + 3])' > "$tmp/standing.js" && command -v node >/dev/null && node -e '
const fs = require("fs");
global.document = {createElement: () => ({textContent: ""})};
global.drawAttentionTo = () => {};
eval(fs.readFileSync(process.argv[1], "utf8"));
const standing = {textContent: "", classList: {toggle() {}},
                  replaceChildren(...parts) { this.textContent = parts.map(part => part.textContent ?? part).join(""); }};
const run = {dataset: {shortfallLb: "0.9", weeks: "1"}, querySelector: () => standing,
             querySelectorAll: () => [{value: "1", dataset: {lbPerBagWeek: "0.3"}}]};
gapRunStanding(run);
console.log(standing.textContent);' "$tmp/standing.js")
if command -v node >/dev/null; then
    is "$standing" "You've added to your weekly projected harvest in this window 0.3 lb, still 0.6 lb shy of the hunger threshold set above." \
       "As a bags box changes, the window's line becomes You've added to your weekly projected harvest in this window N lb, still N lb shy of the hunger threshold set above, or says by how much it clears the line (@hesco, in chat, 2026-12-23 06:07)"
else
    skip "As a bags box changes, the window's line says what the boxes add against the hunger threshold: node isn't here to run the page's script"
fi

empty=$(cd "$code" && python3 -c '
import sys
from garden import webview
page = webview.weeks_page(sys.argv[1])
import re
boxes = re.findall(r"value=\x27([^\x27]*)\x27 data-planting-id=\x27[^\x27]*\x27 data-bags-in-plan=\x27([^\x27]*)\x27", page)
suggested = [box for box in boxes if box[0] and box[0] != box[1]]
print("step=\x270.5\x27 value=\x27\x27 data-planting-id" in page, bool(suggested))' "$fixture")
everywhere=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.AccordionAndRunningTotalTest.test_add_all_reads_every_box_on_the_page_open_or_collapsed 2>&1 | tail -1)
is "$empty $everywhere" "True False OK" \
   "The bags boxes start empty, no count suggested, and Add all these bags takes every box filled in, in open and collapsed windows alike (@hesco, in chat, 2026-12-23 06:27)"

per_week=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GrowingPlantingsOfferedTest.test_the_lean_heading_gives_the_shortfall_per_week 2>&1 | tail -1)
is "$per_week" "OK" \
   "A lean window's heading gives its shortfall in all and per week: less than usual (109.1 lb short, 4.5 lb per week) (@hesco, in chat, 2026-12-23 06:43)"

growing=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GrowingPlantingsOfferedTest 2>&1 | tail -1)
is "$growing" "OK" \
   "Plantings already in the plan are offered too, while their sowing or planting date is ahead, their box prefilled with the bags already in the plan; the running total counts only the change, and Add all sets only the boxes that differ from the plan; garden plant gaps and the report still offer only switched-off plantings (@hesco, in chat, 2026-12-23 06:43)"

wraps=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_the_running_total_breaks_at_its_comma_only_when_too_wide 2>&1 | tail -1)
is "$wraps" "OK" \
   "The running total breaks onto two centered lines at its comma, and only when one line would overflow the window anyway (@hesco, in chat, 2026-12-23 07:09)"
# By eye: narrow the window until the running total no longer fits on one line: it breaks after "lb," and both halves stay centered.

starred=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_the_footnotes_are_numbered_superscripts_in_the_order_the_page_uses_them 2>&1 | tail -1)
is "$starred" "OK" \
   "A hungry window reads nothing* to harvest, with no Show the crops harvest-able then link; a footnote * says what it means and urges planning early to close that window next year, and Available becomes footnote ** (@hesco, in chat, 2026-12-23 07:26)"

exclusive=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_opening_one_window_closes_the_one_open_before 2>&1 | tail -1)
is "$exclusive" "OK" \
   "Opening one hungry window closes the one open before (@hesco, in chat, 2026-12-23 07:26)"
# By eye: open one window, then another: the first closes; its running total, if any, stays under its headline.

find_here=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_find_a_crop_here_clears_the_search_and_redraws_the_windows 2>&1 | tail -1)
is "$find_here" "OK" \
   "On Harvest by Week, setting a crop's bags with Find a crop clears the search and redraws the page, back at Find a crop; while bags typed into the windows are unsaved, it says to press Add all these bags first instead of losing them (@hesco, in chat, 2026-12-23 07:31)"
# By eye: type okra in Find a crop, Add, 1, Set bags: the search clears and the page returns at Find a crop with okra offered in its windows.

numbered=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_the_footnotes_are_numbered_superscripts_in_the_order_the_page_uses_them 2>&1 | tail -1)
is "$numbered" "OK" \
   "The page's footnotes are superscript numbers, in the order the page uses them: hunger threshold, nothing to harvest in @hesco's words, hunger window, available (@hesco, in chat, 2026-12-23 07:45); the glossary's terms are checked in 0480_journal_glossary_feedback.t"

nested=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_no_link_sits_inside_another_on_the_page 2>&1 | tail -1)
is "$nested" "OK" \
   "No link sits inside another, so no stray footnote number splits the View N additional available varieties link (@hesco, in chat, 2026-12-23 09:22: \"spurious numeral four in there\")"

glow=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_the_running_total_glows_each_time_a_bag_count_changes_it 2>&1 | tail -1)
is "$glow" "OK" \
   "Entering a bag count animates the line it changes, drawing the eye to how the numbers entered affect the plan; a reduced-motion setting gets an outline instead (@hesco, in chat, 2026-12-23 09:45)"
# By eye: type a number in a window's box: the line under its headline glows yellow and settles, again with every change.

rewritten=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.ViewAllAndAddACropTest 2>&1 | tail -1)
is "$rewritten" "OK" \
   "The foot of the page reads in two paragraphs, in @hesco's words: the windows are collapsed, click one to see the crops that could fill it; then Find a crop, and Add all these bags to update the plan, which reloads the page (@hesco, in chat, 2026-12-23 15:18)"

threshold_words=$(cd "$code" && python3 -m unittest \
    tests.unit.test_gap_bags.GapBagsTest.test_the_threshold_paragraph_says_how_it_was_set_and_what_people_eat \
    tests.unit.test_gap_bags.GapBagsTest.test_footnote_two_cites_the_guidelines_and_the_yield_guide 2>&1 | tail -1)
is "$threshold_words" "OK" \
   "The threshold paragraph says whether the threshold was set or defaulted, and to how many pounds; what the Dietary Guidelines and homestead growers suggest a person eats, with footnote 2 citing them (@hesco, in chat, 2026-12-23 16:53)"

prefilled=$(cd "$code" && python3 -m unittest tests.unit.test_gap_bags.GapBagsTest.test_the_form_holds_the_configured_value_or_nothing 2>&1 | tail -1)
is "$prefilled" "OK" \
   "The threshold form holds the configured value, or is blank when the key has not been set (@hesco, in chat, 2026-12-23 16:53)"

heading=$(curl -s "http://127.0.0.1:$port/weeks" 2>/dev/null | grep -c "<h2>Hungry weeks &mdash; filling the gap</h2>")
[ -n "$port" ] || heading=$(cd "$code" && python3 -c 'import sys; from garden import webview; print(webview.weeks_page(sys.argv[1]).count("<h2>Hungry weeks &mdash; filling the gap</h2>"))' "$fixture")
is "$heading" "1" \
   "The section's heading reads Hungry weeks — filling the gap (@hesco, in chat, 2026-12-23 19:39: \"lets rename \\\"Hungry weeks\\\" as \\\"Hungry weeks -- filling the gap\\\"\")"

renamed=$(cd "$code" && python3 -c 'import sys; from garden import webview; page = webview.weeks_page(sys.argv[1]); print(">Add these Plantings to the Plan</button>" in page, "Add all these bags" in page)' "$fixture")
is "$renamed" "True False" \
   "The button that saves the boxes reads Add these Plantings to the Plan, and the page names it so (@hesco, in chat, 2026-12-23 19:40: \"rename [Add all these bags] -> [Add these Plantings to the Plan].\")"

