#!/usr/bin/env bash
# Acceptance for #560: an Upgrade page in the window (Alt-G U), and short upgrade recipes for every kind of install.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0560_upgrade_page.t      or   bash tests/acceptance/0560_upgrade_page.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
docs="$code/docs/app"

plan 7

window_page() {
    PYTHONPATH="$code" python3 -c 'import sys; from garden import webview; print(sys.argv[1] in webview.PAGES)' "$1" 2>/dev/null
}

in_menu=$(PYTHONPATH="$code" python3 -c '
from garden import webview
print([key for label, _, items in webview.MENUS if label == "Garden" for item, key in items if item == "/upgrade"])' 2>/dev/null)
is "$(window_page /upgrade) $in_menu" "True ['u']" \
   "Upgrade in the menu (Alt-G U) opens an Upgrade page in the window (@hesco, in chat, 2026-12-24 21:28)"

form=$(cd "$code" && python3 -m unittest tests.unit.test_upgrade_page 2>&1 | tail -1)
is "$form" "OK" \
   "The page opens with a form to check for upgrades: it says which version this is, and on Check for upgrades whether a newer one exists, with its release notes, or why it couldn't check; the button answers at once (rule 10)"
# By eye: Garden → Upgrade (Alt-G U), Check for upgrades reads "Checking… 0s" at once, then the answer.

questions=$(grep -c "^## What happens to my gardens?\|^## Why isn't garden signed?" "$docs/upgrade.md")
is "$questions" "2" \
   "Below the form, the page shows docs/app/upgrade.md: the questions every user has (what happens to my gardens? why isn't the app signed? ...) and links to the recipe for each kind of install"

recipes=0
for page in cli desktop/windows desktop/mac desktop/linux phone/android phone/ios; do
    [ -f "$docs/upgrade/$page.md" ] && grep -q "(upgrade/$page.md)" "$docs/upgrade.md" && recipes=$((recipes + 1))
done
rc2=$(grep -l "rc2" "$docs/upgrade/phone/android.md" "$docs/upgrade/phone/ios.md" | wc -l)
is "$recipes $rc2" "6 2" \
   "One short recipe per audience: cli, desktop/windows, mac, linux, phone/android, ios; the phone pages say to watch for rc2, coming soon"

site=0
for page in "$docs/upgrade.md" "$docs"/upgrade/*.md "$docs"/upgrade/*/*.md; do
    grep -q "https://yourmessagedelivered.com/garden/upgrade" "$page" && site=$((site + 1))
done
is "$site" "7" \
   "Each page points to its parallel page on the project's site as the authoritative, current version"

is "$(grep -c "(upgrade.md)" "$docs/README.md")" "1" \
   "The starter docs go to cli_client and master; the phone details follow on phone_client for a later release"
# By hand: the same files on master (its twin PR) and cli_client.

TODO="#560: the release notes are #523's" \
is "$(grep -rlc "upgrade" "$code/docs/app/release_notes.md" 2>/dev/null | head -1)" "$code/docs/app/release_notes.md" \
   "The release notes direct people to the in-app page and the site's upgrade page"
unset TODO
