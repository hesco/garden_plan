#!/usr/bin/env bash
# Acceptance for #422: merged pull requests struck in open pull requests' dependency lines.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0422_strike_pr_dependencies.t      or   bash tests/acceptance/0422_strike_pr_dependencies.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 5

result=$(cd "$code" && python3 - <<'PYTHON'
from unittest import mock
from garden import dev_roadmap, roadmap

pull_requests = [
    {"number": 401, "body": "Summary that mentions #362.\n\n## Stacked\n\nMerge #362, then #395, first.\n"},
    {"number": 404, "body": "Stacked on #401: merge #395 and #401 first.\n"},
    {"number": 405, "body": "Merge #500 first.\n"},
]
saved = {}
with mock.patch.object(roadmap, "set_pull_request_body", lambda number, body: saved.__setitem__(number, body)):
    changes = dev_roadmap.strike_pull_request_dependencies({362, 395}, pull_requests)
    again = dev_roadmap.strike_pull_request_dependencies({362, 395}, [{"number": 401, "body": saved[401]}])
    dry = {}
    with mock.patch.object(roadmap, "set_pull_request_body", lambda number, body: dry.__setitem__(number, body)):
        would = dev_roadmap.strike_pull_request_dependencies({362, 395}, pull_requests, write=False)

for number, struck in changes:
    print("Struck %s in #%d's dependencies" % (", ".join("#%d" % n for n in struck), number))
print("BODY401|" + saved[401].replace("\n", "|"))
print("SAVED", sorted(saved))
print("AGAIN", again)
print("DRY", would, sorted(dry))
PYTHON
)

like "$(printf '%s' "$result" | grep BODY401)" "Merge ~~#362~~, then ~~#395~~, first" \
     "garden dev roadmap strike strikes every closed ticket and pull request in an open pull request's dependency lines (its Stacked section, and any line saying \"Merge #N ... first\" or \"stacked on #N\")"

like "$result" "Struck #395 in #404's dependencies" "It says which: \"Struck #395 in #401's dependencies\""

like "$(printf '%s' "$result" | grep -e BODY401 -e SAVED -e AGAIN | tr '\n' ' ')" "Summary that mentions #362\..*SAVED \[401, 404\] AGAIN \[\]" \
     "The rest of a pull request's description is left as it is, and a run that finds nothing new changes nothing"

like "$result" "DRY \[\(401, \[362, 395\]\), \(404, \[395\]\)\] \[\]" "--dry-run says what it would strike and changes nothing"

like "$(tr '\n' ' ' <"$code/.github/workflows/roadmap.yml")" "garden dev roadmap strike" \
     "The roadmap workflow does it whenever it strikes the roadmap, so it happens by itself after each merge"
