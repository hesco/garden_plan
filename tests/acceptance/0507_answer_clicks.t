#!/usr/bin/env bash
# Acceptance for #507: every click is answered at once; a slow button says what it's doing until it's done.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0507_answer_clicks.t      or   bash tests/acceptance/0507_answer_clicks.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
guide="$code/.claude/CLAUDE.md"
page_code="$code/garden/webview.py"

plan 4

stated=$(grep -c -E "^10\. A click is answered at once" "$guide")
is "$stated" "1" \
   ".claude/CLAUDE.md states the rule beside rule 9: a click is answered at once, and a slow action says what it is doing until it's done"

report_button=$(grep -c -E 'makeReport\(this\)|working\(button, "Making the PDF…"\)' "$page_code" 2>/dev/null)
TODO="#507: the desktop stack (#356) carries this" \
is "$report_button" "2" \
   "Make the PDF: the button reads \"Making the PDF…\" with the seconds counting, greyed out; then the page says it's handing the PDF to the viewer, then that it's open"

other_buttons=$(grep -c -E 'working\(button, "(Planting the sample|Making your garden|Making the calendar|Sending the calendar)…"\)' "$page_code" 2>/dev/null)
TODO="#507: not built yet" \
is "$other_buttons" "4" \
   "Try out a sample garden, Make my garden, Make the calendar and Send the calendar do the same: the button says what it's doing and counts, and can't be pressed twice"

TODO="#507: not built yet" \
is "listed" "test" \
   "Any button whose action can take more than a second uses the same working() helper, and a test lists the buttons that don't, so a new slow button can't slip by"
