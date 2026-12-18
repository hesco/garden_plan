#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }
gardens="$tmp/Documents/garden_plans"
curated() { tail -n +2 "$code/data/samples/feed_me/$1.csv" | wc -l | tr -d " "; }
flat() { tr '\n' ' '; }

plan 17

fall=$(g gardens sample fall)
like "$(flat <<<"$fall") | $(g gardens list | flat) | $(grep -c ' Arugula\| Kale\| Carrots' <<<"$fall")" \
     "^ok +Sample: fall.*$gardens/sample_fall.* \| .*sample_fall.* \| 3$" \
     "One step: garden gardens sample fall makes Sample: fall in the gardens folder, in your list"
unlike "$(g gardens which)" "sample_fall" \
       "and it never becomes the default"

made=0
for kind in spring summer winter four-season perennial-only; do
    g gardens sample "$kind" | grep -qE "^ok +Sample: $kind" && made=$((made + 1))
done
is "$made $(g gardens sample "four season" --replace | head -1 | grep -c 'Sample: four-season')" "5 1" \
   "Six kinds: spring, summer, fall, winter, four-season, perennial-only; \"four season\" works too"

like "$(g gardens sample)" "name a sample: spring, summer, fall, winter, four-season, perennial-only" \
     "Asked when not given: with nobody at the terminal, it says to name one, and lists them"

rows=$(printf '%s\n' "$fall" | sed -n '/^  code  *one bag each/,/^$/p' | grep -vc '^  code \|^$')
is "$rows" "$(curated fall)" "Fall: every planting of the curated mix, one bag each"
coded=$(printf '%s\n' "$fall" | grep -cE '^  s[0-9]{4} ')
is "$coded" "$(curated fall)" "Each planting shows its code, to size it with garden plant bags CODE N"
like "$fall" "Size one by its code: garden --data-dir .* plant bags s[0-9]{4} 4" \
     "and the output says how: plant bags CODE N"

like "$fall" "aims at 20[0-9][0-9]-09-21 to 20[0-9][0-9]-12-20" \
     "Fall's mix aims at the fall equinox to the winter solstice (the unit tests check every planting's harvest)"

like "$fall" "^  To eat in fall, plant from 20[0-9-]+ to 20[0-9-]+: [0-9]+ in spring, [0-9]+ in summer\\." \
     "Eating in fall means planting in spring and summer: the output says so first, and lists the plantings in planting order"
# Appendix D in ascending chronological order: tests/unit/test_report_plantings_order.py; by eye in the recipe.

winter=$(g gardens sample winter --replace)
like "$(flat <<<"$winter")" "aims at 20[0-9]{2}-12-21 to 20[0-9]{2}-03-20" \
     "The season coming up by default: winter means the next winter to begin, December 21 to March 20"
next_winter=$(( $(sed -n 's/.*aims at 20[0-9][0-9]-12-21 to \(20[0-9][0-9]\)-03-20.*/\1/p' <<<"$winter") + 1 ))
later=$(g gardens sample "winter/$next_winter")
like "$(flat <<<"$later")" "Sample: winter $next_winter.*sample_winter_$next_winter.*aims at $((next_winter - 1))-12-21 to $next_winter-03-20.*Arugula \(variety TBD\) +$((next_winter - 1))-1[12]-[0-9]{2} .* $next_winter-0[23]-" \
     "Another winter only when asked for (winter/2028 or winter 2028), its winter sowings dated the December before it"

old_bed=$(g gardens sample perennial-only started 3)
like "$(grep 'Asparagus' <<<"$old_bed") | $(flat <<<"$old_bed")" \
     "^  s[0-9]{4} +Asparagus crowns +20[0-9][0-9]-.*\| .*Perennials were planted 3 year\(s\) ago; annuals are planted fresh" \
     "started N: perennials are recorded as planted N years ago; the output says annuals are planted fresh"

like "$(grep -A1 'Asparagus' <<<"$old_bed" | head -1)" "^  s[0-9]{4} +Asparagus crowns +20[0-9-]+ +done " \
     "started N: a perennial already in the ground shows its season as done, not started"

if grep -q "Too late for this winter" <<<"$winter"; then
    too_late=$(sed -n '/Too late for this winter/,/For them, ask/p' <<<"$winter")
    first_dates=$(grep -oE '^  s[0-9]{4} .* (20[0-9-]{8}) to' <<<"$too_late" | grep -oE '20[0-9-]{8}' )
    like "$(flat <<<"$too_late") sorted:$( [ "$first_dates" = "$(sort <<<"$first_dates")" ] && echo yes)" \
         "Too late for this winter \(.*\): +their planting time has passed, so they're not in this sample\. +Dates show when they would have harvested, had they been planted on time\. +code +variety +harvest( +late)? +s[0-9]{4} .* sorted:yes" \
         "Too late: each with its variety's code, in the order they would have harvested, the heading said once"
else
    skip "this winter has nothing too late to plant today; tests/unit/test_samples.py checks it on a fixed date"
fi

like "$fall" "planned for the example site" \
     "Your site: with no garden yet, it plans for the example site, and says so"

like "$(g gardens sample fall)" "already made.*garden gardens open sample_fall.*--replace" \
     "Made twice: garden says it's made, how to open it, and --replace"

like "$fall" "Next: see it as a report: garden --data-dir $gardens/sample_fall/data report build" \
     "See it: the output ends with how to build its report"
# --report builds the report right away: by hand in the PR's recipe, since it needs Chromium.

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #277: garden gardens sample KIND [started N], a sample garden in one step. One test per checkbox in
# the ticket's "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command (GARDEN=/path to
# choose one) in a throwaway HOME; never your own gardens.
#
# Checked elsewhere: each seasonal mix's harvests against its season, four-season, perennials only, `--replace`
# leaving a garden of yours alone, and borrowing your site (tests/unit/test_samples.py); the quick start
# (docs/app/getting_started.md, step 0); make_sample() for the API (garden/samples.py).
#   prove tests/acceptance/0277_gardens_sample.t
# ---------------------------------------------------------------------------------------------------------------------
