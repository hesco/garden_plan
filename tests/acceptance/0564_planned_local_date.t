#!/usr/bin/env bash
# Acceptance for #564: bags added mark a planting planned; Progress dates in local time, not UTC.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0564_planned_local_date.t      or   bash tests/acceptance/0564_planned_local_date.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 2

unit() {
    (cd "$code" && python3 -m unittest "$@" 2>&1 | tail -1)
}

status=$(unit tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_bags_added_make_a_planting_planned_and_none_make_it_new_again tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_a_planting_further_along_keeps_its_status)
is "$status" "OK" \
   "Bags added to a planting mark it planned; set back to 0, a planting that was only planned is new again; one further along keeps its status (@hesco, in chat, 2026-12-24 21:42)"

local_date=$(unit tests.unit.test_plan_bags_harvests.PlanBagsAndHarvestsTest.test_empty_date_fields_get_today_on_this_computer_s_calendar_not_utc)
is "$local_date" "OK" \
   "An empty Progress date shows today on this computer's calendar, not UTC's: at 21:42 on 2026-12-24 in New York it reads 2026-12-24 (@hesco, in chat, 2026-12-24 21:42)"
# By eye: after 7 p.m. in New York, the Plan page's empty Progress dates show today, not tomorrow.
