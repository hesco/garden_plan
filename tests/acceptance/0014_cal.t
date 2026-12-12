#!/usr/bin/env bash
# Acceptance for #14's `garden cal` (PR #85, as revised after the maintainer's review on #14, 2026-12-08): one event
# a week with tasks by default, with a reminder; one per task on request; harvests only when asked for.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME.
#   prove tests/acceptance/0014_cal.t      or   bash tests/acceptance/0014_cal.t
# By hand only (named here so the gap shows): importing the file into a calendar app, and importing a newer file
# updating the events rather than duplicating them (the UIDs below are what makes that work).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
count() { grep -c "$1" "$2"; }                 # count PATTERN FILE

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
# The fixture's fall plantings stand through winter, which adds #180's weekly soil-temperature reminder; these checks
# count the planting tasks #14 promised, so the reminder is off here (0180_soil_temp.t checks it).
g config set calendar.soil_temperature no >/dev/null
ics="$tmp/g/data/local/out/garden_plan_2027.ics"

plan 17

# ---------------------------------------------------------------- the default: one event a week with tasks
out=$(g cal)
ok $? "garden cal writes the calendar"
like "$out" "Wrote 24 event\(s\) \(70 task\(s\), one event per week with any\)" "70 planting tasks become 24 weekly events"
is "$(count '^BEGIN:VEVENT' "$ics")" 24 "24 events in the file"
is "$(count '^BEGIN:VALARM' "$ics")" 24 "each weekly event has a reminder"
like "$(cat "$ics")" "TRIGGER;RELATED=START:PT8H" "the reminder is at 8 in the morning"
is "$(grep '^DTSTART' "$ics" | sed 's/.*://' | while read -r day; do date -d "$day" +%u; done | sort -u | tr -d '\n')" 1 \
   "every weekly event is on a Monday"
is "$(count '^SUMMARY:Garden this week: ' "$ics")" 24 "each title starts 'Garden this week:'"
unfolded=$(sed ':a;N;$!ba;s/\r\n //g' "$ics" | tr -d '\r')
like "$unfolded" "SUMMARY:Garden this week: sow French sorrel\\\\, Mustard greens\\\\, Sea kale" \
     "the title names what to do (the week of 2027-02-22)"
like "$unfolded" "Sat 2027-02-27: Basil \(variety TBD\)" "the description lists each task with its own date"
is "$(count '^SUMMARY:Harvest' "$ics")" 0 "no harvest events by default"
first_uids=$(grep '^UID' "$ics")
g cal >/dev/null
is "$(grep '^UID' "$ics")" "$first_uids" "the UIDs are the same on a rebuild, so a re-import updates"

# ---------------------------------------------------------------- one event per task
like "$(g cal --each)" "Wrote 70 event\(s\)" "--each: one event per task"
g config set calendar.events each >/dev/null
like "$(g cal)" "Wrote 70 event\(s\)" "calendar.events = each in garden.toml does the same"
g config set calendar.events weekly >/dev/null

# ---------------------------------------------------------------- harvests on request
like "$(g cal --with-harvest)" "Wrote 54 event\(s\) \(130 task\(s\)" "--with-harvest adds the 60 harvest starts"
like "$(g cal --harvest-only)" "Wrote 39 event\(s\) \(60 task\(s\)" "--harvest-only: only the harvests"
like "$(g cal --with-harvest --harvest-only)" "argument --harvest-only: not allowed with argument --with-harvest" "they can't be combined"

# ---------------------------------------------------------------- from a date
like "$(g cal --from 2027-06-01)" "Wrote 10 event\(s\) \(24 task\(s\)" "--from 2027-06-01 leaves out earlier tasks"
