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

plan 4

next_year=$(( $(date +%Y) + 1 ))
fall=$(g gardens sample "fall/$next_year")
spring=$(g gardens sample "spring/$next_year")

like "$(flat <<<"$fall") || $(flat <<<"$spring")" \
     "Turnips .*Radishes .*\|\|.*Peas, English .*Turnips .*Radishes .*Swiss chard" \
     "Each seasonal mix includes the #286 crops whose windows harvest a week or more in that season, at the window that feeds it most"

unlike "$(sed -n '/code   one bag/,/^$/p' <<<"$fall")" "Peas, English|Snap beans|Winter squash|Cantaloupe" \
       "Crops that would feed a season only a few days, or not at all, are left out of it"

like "$(g gardens sample perennial-only | grep Rhubarb)" "^  s[0-9]{4} +Rhubarb \(crowns\) " \
     "Rhubarb joins the perennial-only mix"

outside=$(sed -n '/code   one bag/,/^$/p' <<<"$fall" \
    | grep -oE '20[0-9]{2}-[0-9]{2}-[0-9]{2} to 20[0-9]{2}-[0-9]{2}-[0-9]{2}' \
    | awk -v first="$next_year-09-21" -v last="$next_year-12-20" '$3 < first || $1 > last' )
like "rows outside fall: [${outside}]" "^rows outside fall: \[\]$" \
     "Every crop in a mix still harvests in its season (fall here; tests/unit/test_samples.py checks every mix)"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #303: the sample gardens' curated mixes gain #286's crops (data/samples/feed_me/*.csv), where the
# model's harvest dates put them in the season. One test per checkbox in the ticket. Runs next year's seasons so the
# test doesn't depend on today's date.
# ---------------------------------------------------------------------------------------------------------------------
