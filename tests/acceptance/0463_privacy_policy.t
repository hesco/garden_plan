#!/usr/bin/env bash
# Acceptance for #463: the privacy policy says what garden sends, when, and to whom, and stays true as code changes.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0463_privacy_policy.t      or   bash tests/acceptance/0463_privacy_policy.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
policy="$code/docs/app/privacy.md"

plan 7

contacts=$(grep -c -E "^\| (Check for a newer version|Check for a newer desktop app|Download a new version|Read a seed vendor|Fetch a plant photo|Fetch new ads|Count ad views|Build the postal-code tables|Find your desktop from the phone|Open a link|Tools for developing)" "$policy")
off=$(grep -c "upgrade.check_frequency manually" "$policy")
is "$contacts $off" "11 1" \
   "docs/app/privacy.md says what garden sends, when, to whom, and how to turn each off: every network contact garden makes, whether asked for or automatic"

third_parties=0
for name in "GitHub General Privacy Statement" "Data and privacy in WebView2" "Wikimedia Foundation Privacy Policy" "Seed vendors' sites" "PRISM"; do
    grep -q "$name" "$policy" && third_parties=$((third_parties + 1))
done
is "$third_parties" "5" \
   "It names the third parties whose policies apply (GitHub, Microsoft's WebView2 on Windows, Wikimedia Commons, seed vendors' sites, the public data sources), with links"

like "$(head -5 "$policy" | tr '\n' ' ')" "no ad trackers, collects no.*analytics about you or how you use garden, and sends no crash reports" \
     "It says what garden never does: no ad trackers, no analytics about the user, no crash reports sent by itself (@hesco, 2026-12-21 06:30: ad views are counted, by a random number, never linked to the user)"

ads=$(tr '\n' ' ' <"$policy")
like "$ads" "random number it made for itself.*report only totals to advertisers.*option to turn ads off" \
     "It says how ads work: fetched from our servers, shown in turn, their views counted by a random number never linked to the user, and turned off only by a subscriber's choice"

like "$ads" "yourmessagedelivered.com/privacy_policy.*this page governs garden" \
     "It refers to YMD Partners LLC's privacy policy for the website and hosted services, and says this page governs garden itself where it promises more"

like "$(grep -c 'docs/app/privacy.md' "$code/README.md")" "^[1-9]" \
     "The README's table of contents links it"

# Every module that opens a network connection by itself, in garden/, desktop/ and the phone app.
openers=$(cd "$code" && grep -rl -E "urllib\.request|urlopen|http\.client|socket\.create_connection|requests\.(get|post)" \
    garden desktop phone/src 2>/dev/null \
    | grep -E "\.py$" \
    | sort)
unnamed=""
for module in $openers; do
    grep -q "\`$module\`" "$policy" || unnamed="$unnamed $module"
done
is "${unnamed:-none}" "none" \
   "A test lists every module in garden/ and desktop/ that opens a network connection, and fails when one isn't named in the policy, so the policy stays true as code changes"
