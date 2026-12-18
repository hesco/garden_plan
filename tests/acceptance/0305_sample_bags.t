#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }
flat() { tr '\n' ' '; }
pounds() { sed -n 's/.*Projected harvest at [^:]*: \([0-9.]*\) lb.*/\1/p' | head -1; }

plan 6

next_year=$(( $(date +%Y) + 1 ))
fall=$(g gardens sample "fall/$next_year")
like "$(grep -E 'code +one bag each' <<<"$fall") | $(flat <<<"$fall")" \
     "harvest +lb +why .*Projected harvest at one bag each: [0-9.]+ lb in fall; [0-9.]+ lb in all\. +Estimates from each crop's typical yield" \
     "The sample's summary gives the projected harvest, per planting and in total, at the bags it was made with, and says it's an estimate"

like "$(flat <<<"$fall")" "Size one by its code: garden --data-dir .* plant bags s[0-9]{4} 4 .*Size them all: +garden gardens sample fall $next_year bags 6 --replace" \
     "The summary says how to change one planting's size (plant bags CODE N) and how to make the whole sample bigger (bags N)"

old_bed=$(g gardens sample perennial-only)
big_bed=$(g gardens sample perennial-only bags 6 --replace)
one=$(pounds <<<"$old_bed")
six=$(pounds <<<"$big_bed")
like "$(grep -c '^  s[0-9]\{4\} ' <<<"$big_bed") plantings, $(grep -E 'code +6 bags each' <<<"$big_bed" | wc -l) heading, grew: $(awk -v a="$one" -v b="$six" 'BEGIN { print (b > 5 * a) ? "yes" : "no" }')" \
     "^1[0-9] plantings, 1 heading, grew: yes$" \
     "garden gardens sample KIND bags N makes the sample with N bags of every planting; the projected harvest grows to match"

like "$(g gardens sample perennial-only started 3 bags 4 | grep -E 'code +4 bags each|Perennials were planted 3' | wc -l) $(g gardens sample "winter/$next_year" --bags 4 | grep -cE 'code +4 bags each')" \
     "^2 1$" \
     "bags N combines with the rest: started N, a year, --bags N"

like "$(cd "$tmp" && "$(dirname "$GARDEN")/python3" -c 'from garden import samples; s = samples.make_sample("perennial-only", bags=2, replace=True); print(s["bags"], s["harvest"]["lb"] > 0, all(p.harvest_lb is not None for p in s["plantings"]))' 2>&1)" \
     "^2 True True$" \
     "make_sample(kind, bags=N) returns the projected harvest per planting and in total, for the GUI and the API"

like "$(g gardens sample perennial-only bags 3 --replace | grep -E 'code +3 bags each') | $(g gardens sample perennial-only --replace | grep -E 'code +one bag each')" \
     "3 bags each.*\| .*one bag each" \
     "Remade with --replace at another size, the sample takes the new size"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #305: a sample's projected harvest ("31 lb in fall; 44 lb in all", Q1) and `bags N`, the same N for
# every planting (Q2). One test per checkbox in the ticket. Seasonal samples use next year's seasons, so the test
# doesn't depend on today's date.
# ---------------------------------------------------------------------------------------------------------------------
