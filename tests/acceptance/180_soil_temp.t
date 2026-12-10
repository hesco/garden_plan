#!/usr/bin/env bash
# Acceptance for #180: docs/soil_temp.md, the growing.winter setting, and a weekly soil-temperature reminder in
# garden cal through each cold season (first fall frost to last spring frost).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/180_soil_temp.t      or   bash tests/acceptance/180_soil_temp.t
# By hand: import the .ics into a calendar app; the cold-season weeks show "measure soil temperature in bags and beds".
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
code=$(cd "$here/../.." && pwd)
page="$code/docs/soil_temp.md"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }
reminders() {     # how many weeks carry the soil-temperature task in the garden's calendar (0 when none, or no file)
    local count
    count=$(grep -c "^SUMMARY:.*measure soil temperature in bags and beds" "$1"/data/local/out/garden_plan_2027.ics 2>/dev/null)
    echo "${count:-0}"
}

plan 11

like "$(tr '\n' ' ' < "$page")" "soil thermometer.*early in the morning.*about 2 inches.*4 to 6 inches.*date,time,where,depth_in,temperature,unit,note" \
     "docs/soil_temp.md: a soil thermometer, early morning, 2 in and 4-6 in, each bag size and bed, weekly, and a CSV layout for #181"

g init "$tmp/cold" --non-interactive --no-default --no-link --year 2027 --winter yes >/dev/null
g init "$tmp/warm" --non-interactive --no-default --no-link --year 2027 >/dev/null
is "$(cd "$tmp/cold" && g config get growing.winter)$(cd "$tmp/warm" && g config get growing.winter)" "TrueFalse" \
   "garden init asks whether the grower keeps gardening through the cold (--winter yes; default no)"
like "$(cd "$tmp/warm" && g config show --all)" "growing.winter.*soil-temperature reminder" "config show --all explains it"

(cd "$tmp/cold" && g cal >/dev/null)
like "$(reminders "$tmp/cold")" "^3[0-9]$" "with growing.winter yes, garden cal reminds every week of each cold season"
like "$(tr -d '\r' < "$tmp/cold/data/local/out/garden_plan_2027.ics" | tr -d '\n ')" "Earlyinthemorning.*docs/soil_temp.md" \
     "(saying how, and pointing to docs/soil_temp.md)"

out=$(cd "$tmp/warm" && g plant enable "Kale (variety TBD)" --window FFF27 --bags 1 -y >/dev/null && g cal)
like "$(reminders "$tmp/warm")" "^1[0-9]$" "with it no, but a planting in the ground in the cold season, the reminder is there for that season"
like "$(tr -d '\r' < "$tmp/warm/data/local/out/garden_plan_2027.ics" | tr -d '\n ')" 'forKale\(varietyTBD\)\\,intheground' \
     "and names the planting"
like "$out" "Includes 1[0-9] weekly soil-temperature reminder\(s\) .*--no-soil-temperature leaves them out" \
     "garden cal says how many reminders it added, and how to leave them out"

rm -f "$tmp/warm/data/local/out/garden_plan_2027.ics"
(cd "$tmp/warm" && g cal --no-soil-temperature >/dev/null)
is "$(reminders "$tmp/warm")" 0 "--no-soil-temperature leaves the reminder out for one run"
rm -f "$tmp/warm/data/local/out/garden_plan_2027.ics"
(cd "$tmp/warm" && g config set calendar.soil_temperature no >/dev/null && g cal >/dev/null)
is "$(reminders "$tmp/warm")" 0 "calendar.soil_temperature = no leaves it out for good"

g init "$tmp/summer" --non-interactive --no-default --no-link --year 2027 >/dev/null
(cd "$tmp/summer" && g plant enable "Basil (variety TBD)" --window LSF27 --bags 1 -y >/dev/null && g cal >/dev/null)
is "$(reminders "$tmp/summer")" 0 "with neither, no soil-temperature reminder"
