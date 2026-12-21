#!/usr/bin/env bash
# #388: the phone's three-dot menu, every entry present, dust pages with Back; Export the log on the Sync page (#390).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}

phone_test() {
    (cd "$code/phone" && TOGA_BACKEND=toga_dummy "$python" -m pytest -q -p no:cacheprovider tests/test_app.py -k "$1" 2>&1 | tail -1)
}

plan 7

menu=$(cd "$code" && "$python" -I -c "
import sys
sys.path[:0] = ['phone/src']
from garden_phone import pages
print(' | '.join(entry.title for entry in pages.MENU))")
is "$menu" "Garden log | Due this week | View plan | Sync desktop with phone | Wish list | Documentation | Configuration | garden-plan, the desktop app, explained | About" \
   "A three-dot menu lists, in this order: Garden log (straight back to the form; @hesco, 2026-12-21), Due this week, View plan, Sync desktop with phone, Wish list, Documentation, Configuration, garden-plan (the desktop app) explained, About; Export the log is on the Sync page (@hesco, 2026-12-20)"

if ! "$python" -c "import pytest, toga" 2>/dev/null; then
    for count in 1 2 3 4; do
        skip "pytest and toga aren't installed for $python (pip install pytest toga-core toga-dummy)"
    done
else
    like "$(phone_test "not_built_yet")" "^1 passed" \
         "An entry not built yet opens an \"Excuse our dust\" page: what it will do, the ticket it's on, and only a Back button"
    like "$(phone_test "back_returns")" "^9 passed" \
         "Every page's Back button returns to the page it was opened from (one test per menu entry)"
    like "$(phone_test "export_lives_on_sync")" "^1 passed" \
         "Export the log is a button of its own look on the Sync page, which it is the hand-carried form of; Save stands alone"
    like "$(phone_test "about_and_the_desktop")" "^1 passed" \
         "About and garden-plan explained have their text, not dust"
fi

like "$(tr '\n' ' ' <"$code/phone/tools/phone_acceptance.py")" "for entry in pages_to_check:.*check_menu_entry\(entry\)" \
     "phone/tools/phone_acceptance.py opens every menu entry, checks its page, presses Back, and checks the main form is back"

# By hand: on the phone, the ⋮ menu shows every entry, and the phone's own Back gesture goes back a page.
skip "By hand: on the phone, the menu shows every entry, and the Back gesture goes back a page"
