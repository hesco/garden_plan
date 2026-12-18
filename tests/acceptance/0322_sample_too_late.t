#!/usr/bin/env bash
# #322: a sample calls a crop "too late" only when its planting time has passed; sweet potato feeds the fall.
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
today=$(date +%F)
this_year=$(date +%Y)

plan 4

# The ticket's case: a site whose frosts come a few weeks before the example site's (last in spring March 20,
# first in fall November 15), so sweet potato's harvest window ended a day before fall began. A sample uses the
# site of your default garden.
g init --yes --name "Early frosts" --last-spring-frost 03-20 --first-fall-frost 11-15 >/dev/null

# The fall to ask for: next year's, whose plantings (from late February) are all still ahead; from February on,
# the year after. The checks keep meaning the same thing every day.
if [[ $(date +%m-%d) < "02-01" ]]; then
    fall_year=$this_year
else
    fall_year=$((this_year + 1))
fi
fall=$(g gardens sample fall "$fall_year")
plantings=$(sed -n '/^  code  *one bag each/,/^$/p' <<<"$fall")
like "$(grep -c 'Sweet potato' <<<"$plantings") $(grep -c 'Sweet potato' <<<"$(sed -n '/Too late/,$p' <<<"$fall")")" \
     "^1 0$" \
     "garden gardens sample fall $fall_year lists sweet potato among the plantings, not as too late"

# Every planting date for that fall is still ahead, so nothing in it can be too late.
like "$(grep -c 'Too late' <<<"$fall") $(grep -cE '^ok +Sample: fall' <<<"$fall")" "^0 1$" \
     "A crop is called too late only when its last planting date for the season is before today"

# The crops still in time that harvest less than a week in the season: listed apart, with their planting date,
# which is today or later, and never under "Too late".
outside=""
for kind in winter spring summer fall; do
    made=$(g gardens sample "$kind" --replace)
    if grep -q "Harvests outside this $kind" <<<"$made"; then
        outside=$(sed -n "/Harvests outside this $kind/,/^\$/p;/^  code  *variety  *plant/,/^\$/p" <<<"$made")
        too_late=$(sed -n '/Too late/,/For them, ask/p' <<<"$made")
        break
    fi
done
if [[ -n $outside ]]; then
    planted=$(grep -oE '^  [su][0-9]{4} .* ([0-9]{4}-[0-9]{2}-[0-9]{2})  [0-9]{4}' <<<"$outside" \
              | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' | sort | head -1)
    crops=$(grep -oE '^  [su][0-9]{4} ' <<<"$outside" | sort)
    in_both=$(comm -12 <(echo "$crops") <(grep -oE '^  [su][0-9]{4} ' <<<"$too_late" | sort) | grep -c .)
    in_time=no
    [[ ! $planted < $today ]] && in_time=yes
    like "$(flat <<<"$outside") | planted from $planted, today or later: $in_time | in both lists: $in_both" \
         "Harvests outside this .*still in time to plant.* plant +harvest .* \| planted from [0-9-]+, today or later: yes \| in both lists: 0$" \
         "A crop still in time that harvests outside the season is listed apart, as \"harvests outside\", with its dates, and no \"too late\""
else
    skip "no season coming up has a crop that is in time but harvests outside it today; tests/unit/test_samples.py checks it on a fixed date"
fi

sweet_potato=$(g --data-dir "$tmp/Documents/garden_plans/sample_fall_$fall_year/data" -v \
                 crops show "Sweet potato (slips, variety TBD)" days_to_harvest harvest_window_days)
like "$(flat <<<"$sweet_potato")" \
     "days_to_harvest +90 +researched +source: https://hgic\.clemson\.edu/.* harvest_window_days +60 +researched +source: https://ag\.purdue\.edu/" \
     "Sweet potato's days to harvest and harvest window come from extension guidance, each marked researched with its source"
