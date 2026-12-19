#!/usr/bin/env bash
# #390, its first part: the phone finds garden on the home network, one HTTP question per address on the sync port.
# The sync itself, and the desktop's `garden server run`, come later: their tests are TODO.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}

phone_test() {
    (cd "$code/phone" && TOGA_BACKEND=toga_dummy "$python" -m pytest -q -p no:cacheprovider tests -k "$1" 2>&1 | tail -1)
}

plan 8

if ! "$python" -c "import pytest, toga" 2>/dev/null; then
    for count in 1 2 3 4 5; do
        skip "pytest and toga aren't installed for $python (pip install pytest toga-core toga-dummy)"
    done
else
    like "$(phone_test "every_neighbour or look_for_gardens_asks")" "^2 passed" \
         "The phone finds the desktop by itself: it asks each address of its own network (x.x.x.1 to 254) on the sync port, one ordinary HTTP request each, nothing privileged"
    like "$(phone_test "sync_says_which_port")" "^1 passed" \
         "While it looks, the phone says it is scanning port 8000 (or the configured port), with a link to Configuration to change it"
    like "$(phone_test "a_garden_answering or anything_else_on_the_port")" "^2 passed" \
         "A desktop answers GET /api/v1/garden with software, version, garden and computer; anything else on that port is passed over"
    like "$(phone_test "one_garden_found")" "^1 passed" \
         "One found: the phone says which, and uses it. Several: the phone lists them by garden and computer, and the gardener picks one. None: the phone says so, and how to start garden server run"
    like "$(phone_test "configuration_changes_the_port")" "^1 passed" \
         "The address can also be typed by hand on Configuration, and the port changed there"
fi

like "$(tr '\n' ' ' <"$code/phone/tools/android_screenshots.sh")" "garden_identity_stub.py --port 8000.*--expect-garden" \
     "On the emulator, Sync finds a garden answering at 10.0.2.2:8000 (phone_acceptance.py --expect-garden)"

TODO="#390: garden server run is not built yet"
ok 1 "garden server run serves it on port 8000 by default; --port, or local_server.port in garden.toml, changes it"
ok 1 "A sync sends the phone's new log entries to the desktop over the shared network, with a receipt back"
unset TODO
