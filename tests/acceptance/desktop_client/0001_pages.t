#!/usr/bin/env bash
# #334: what the desktop client's pages show, on any platform, driven by Playwright in a throwaway garden.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/desktop.sh"

plan 6

reason=$(cannot_run_because)
[ -z "$reason" ] || skip_all 6 "$reason"
serve_a_garden

all_pages=$(browser pages "$server_url")
like "$(printf '%s\n' "$all_pages" | awk -F'|' '$4 != 0 || $2 == "" || $3 == "" {print "broken: " $0} END {print NR " pages"}')" \
     "^[1-9][0-9]* pages$" \
     "Every page loads with its title and its navigation, and no script error"
diag "pages: $(printf '%s' "$all_pages" | cut -d'|' -f1 | tr '\n' ' ')"

in_the_window=$(browser plan-rows "$server_url" | cut -d'|' -f1 | sort -u)
on_the_command_line=$(garden_here plant list --enabled | tail -n +2 | cut -d, -f1 | tr -d '"' | sort -u)
is "$in_the_window" "$on_the_command_line" \
   "The Plan page shows the same plantings as garden plant list --enabled"

answer=$(browser enable "$server_url" "Carrots (variety TBD)" 1)
like "$(garden_here plant list --enabled | grep -c 'Carrots (variety TBD)') | $(printf '%s' "$answer" | grep '^rows:')" \
     "^[1-9][0-9]* \| rows: [1-9]" \
     "Adding a variety through the Plan page's form adds it to the plan, as garden plant list then shows"
diag "the preview said: $(printf '%s' "$answer" | head -1)"

saved=$(browser record "$server_url" "Kale (variety TBD)" seeded 2027-03-01)
like "$(garden_here plant list --enabled | grep "Kale (variety TBD)" | head -1)" ",seeded," \
     "Recording progress through a row's Save button changes that planting's status, as garden plant list shows"
diag "the row said: $saved"

# found by this test on the prototype, 2026-12-18: the progress table's status picker and date have no label
TODO="#334: label the Plan page's progress fields (status, date) when the pages come to master (#101)"
is "$(browser unlabelled "$server_url")" "" \
   "Every form field has a label (what a screen reader reads)"
unset TODO

like "$(printf '%s' "$answer" | tail -1)" "^script errors: 0$" \
     "Using the forms raises no script error"
