#!/usr/bin/env bash
# Acceptance for #106 (garden education: a library of lessons, indexed by month, crop, family and topic), PR #117 (step 1)
# and PR #121 (step 2). Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a
# throwaway HOME; never your own garden. The library ships empty (#106 Q2); the lessons here point at example.org.
#   prove tests/acceptance/106_learn.t      or   bash tests/acceptance/106_learn.t
# The month checks follow today's date. `learn check` reaches the web: set GARDEN_TEST_NETWORK=1 to run it.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" LC_ALL=C
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
this_month=$(date +%B)
next_month=$("$python" -c 'import datetime; today = datetime.date.today(); print(datetime.date(today.year + today.month // 12, today.month % 12 + 1, 1).strftime("%B"))')
next_month_number=$("$python" -c 'import datetime; print(datetime.date.today().month % 12 + 1)')
add() { g learn add "$@" --by "acceptance test" -y; }

plan 20

# Commands: this month and next, from your own plan.
now=$(g learn now)
like "$(printf '%s\n' "$now" | head -1)" "^$this_month$" "garden learn now starts with this month"
like "$(printf '%s\n' "$now" | grep -A1 "^$next_month$")" "^  your plan: " "and goes on to next month, each with what your plan does"
planned=$(printf '%s\n' "$now" | sed -n 's/^  your plan: //p' | tr ',' '\n' | sed -n 's/^ *\(.*\) (\([0-9-]*\))$/\1|\2/p' | head -1)
if [ -z "$planned" ]; then
    skip "your plan has nothing to do this month or next"
else
    like "$(g plant list --enabled --dates | grep -F "${planned%%|*} —" | grep -cF ",${planned##*|},")" "^[1-9]" \
         "from the plan's own action dates (${planned%%|*}, ${planned##*|})"
fi
like "$(g learn about Brassicaceae)" "^Brassicaceae \(family\): 0 lesson" "the library ships empty"
report_text() {     # the report as text, or nothing when it can't be built here (Chromium, pdftotext)
    command -v pdftotext >/dev/null || return 0
    g report build >/dev/null || return 0
    pdftotext -layout data/local/out/report/garden_plan_2027_report.pdf - 2>/dev/null
}
empty_report=$(report_text)
if [ -z "$empty_report" ]; then
    skip "the report needs Chromium (playwright) and pdftotext"
else
    is "$(printf '%s\n' "$empty_report" | grep -c "^ *Learn:")" 0 "with an empty library, the report's pages are unchanged (no Learn block)"
fi
is "$(g learn check; echo "exit $?")" "The library is empty: \`garden learn add URL ...\`.
exit 0" "learn check on an empty library has nothing to do"

# Add a lesson a person chose; nothing is fetched (rule 7).
like "$(add https://example.org/kale-in-winter --title "Sowing kale in winter" --description "Why late-fall kale is sweet." --crop kale --month "$(date +%-m)")" \
     "^Added sowing-kale-in-winter\." "garden learn add records a lesson someone chose"
add https://example.org/brassica-pests --title "Brassica pests" --description "Cabbage worms and how to stop them." --family Brassicaceae >/dev/null
add https://example.org/hardening-off --title "Hardening off" --description "A week outdoors, a little longer each day." --topic seed-starting --month "$next_month_number" >/dev/null
add https://example.org/comfrey-tea --title "Comfrey tea" --description "Steep, strain, dilute before use." --topic fertiliser >/dev/null

# Categories.
like "$(g learn now | sed -n "1,/^$next_month$/p")" "Sowing kale in winter" "1. what to plant this month: a lesson filed under it shows in learn now"
like "$(g learn now | sed -n "/^$next_month$/,\$p")" "Hardening off" "2. what to prepare for next month"
kale_lessons=$(g learn about "Kale 'Dwarf Siberian'")
like "$kale_lessons" "^Kale 'Dwarf Siberian' \(variety\): 2 lesson" "3. a variety inherits its crop's and its family's lessons"
like "$(printf '%s\n' "$kale_lessons" | grep -A2 "Brassica pests")" "\[family: Brassicaceae\]" "(the family's, Brassicaceae)"
like "$(g learn about fertiliser | head -2 | tr '\n' ' ')" "^fertiliser \(topic\): 1 lesson.* - Comfrey tea" "4. brew my own fertilisers: lessons by topic"

# The library in the database, dumped to text for review.
like "$(g data dump)" "wrote .*/data/learning/resources\.csv" "the library is dumped to data/learning/, like the other shared tables"
is "$(g data sql "SELECT family, provenance FROM crop_families WHERE crop = 'kale'" | tail -1)" "Brassicaceae,estimated" \
   "families: each crop has a plant family, with provenance"

# Where it shows: the report's variety pages, the crop's lessons first, then the family's.
full_report=$(report_text)
if [ -z "$full_report" ]; then
    for i in 1 2; do skip "the report needs Chromium (playwright) and pdftotext"; done
else
    like "$(printf '%s\n' "$full_report" | grep -c "^ *Learn:")" "^[1-9]" "a Learn block on the report's variety pages"
    like "$(printf '%s\n' "$full_report" | grep -A2 "^ *Learn:" | grep -m1 -A1 "Sowing kale in winter" | tr -s ' ' | tr '\n' '|')" \
         "Sowing kale in winter: .*\| ?Brassica pests: " "on kale's page, the crop's lesson first, then the family's"
fi
TODO="after #105 and #115: GET /learn and its serve page; the phone view is #104"
is "$(g learn --help | grep -c serve)" 1 "a Learn section in garden serve"
TODO=""

# Link health: one request per link, when asked, honouring robots.txt (rule 7).
if [ "${GARDEN_TEST_NETWORK:-}" != 1 ]; then
    for i in 1 2 3; do skip "reaches the web: set GARDEN_TEST_NETWORK=1"; done
else
    add https://github.com/hesco/garden_plan/no-such-page --title "A page that is gone" --description "Should be reported as gone." --family Brassicaceae >/dev/null
    checked=$(g learn check --sleep 1); status=$?
    like "$checked" "^gone +A page that is gone" "learn check reports a dead link"
    like "$checked" "link\(s\) checked, [1-9][0-9]* to look at" "and counts what to look at"
    is "$status" 4 "exit 4: something to look at"
fi
