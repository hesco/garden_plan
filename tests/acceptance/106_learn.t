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

plan 15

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

# Where it shows; link health.
TODO="#106 step 2 (PR #121): lessons on the report's variety pages"
like "$(g report build >/dev/null; pdftotext data/local/out/report/garden_plan_2027_report.pdf - 2>/dev/null)" "Learn:" \
     "a Learn block on the report's variety pages"
TODO="#106 step 2 (PR #121): garden learn check"
like "$(g learn check --help)" "usage: garden learn check" "garden learn check reports dead or moved links, when asked"
TODO="after #105 and #115: GET /learn and its serve page; the phone view is #104"
is "$(g learn --help | grep -c serve)" 1 "a Learn section in garden serve"
