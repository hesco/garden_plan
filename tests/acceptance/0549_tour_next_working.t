#!/usr/bin/env bash
# Acceptance for #549: the tour's Next to another page answers at once.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0549_tour_next_working.t      or   bash tests/acceptance/0549_tour_next_working.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 3

unit() {
    (cd "$code" && python3 -m unittest "tests.unit.test_tour.TourButtonsAnswerAtOnceTest.$1" 2>&1 | tail -1)
}

is "$(unit test_a_step_on_another_page_or_the_end_says_what_it_is_doing_with_the_seconds)" "OK" \
   "Next (and Back) on a step whose next one is on another page reads what it's doing at once, greyed out, with the seconds counting (working(), rule 10), until that page shows (@hesco, in chat, 2026-12-24 14:26)"
# By eye: in the tour, step 5 "Your plan", click Next: it reads "Opening the page… 0s" at once, until Harvest by Week shows.

is "$(unit test_every_tour_button_greys_out_so_the_tour_moves_one_step)" "OK" \
   "A second click while it's working does nothing: the tour moves one step, not three"

same_page=$(cd "$code" && python3 -c '
from garden import webview
script = webview.SCRIPT[webview.SCRIPT.index("function moveTour("):]
script = script[:script.index("\n}\n")]
print("working(clicked, TOUR.labels.opening)" in script and "} else if (TOUR.steps[next].page !== window.location.pathname)" in script)
')
is "$same_page" "True" \
   "Steps on the same page move as quickly as they do now, with no indicator flashing"
