#!/usr/bin/env bash
# Acceptance for #206: `garden report` subcommands that query the garden log (#154). A design note first; the
# subcommands wait on the maintainer's choices and on the log itself, so their lines are TODO.
#   prove tests/acceptance/0206_log_reports.t      or   bash tests/acceptance/0206_log_reports.t
# By hand: read docs/dev/log_reports.md and answer #206's Questions on Design.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
note="$code/docs/dev/log_reports.md"

plan 4

like "$(grep -c '^\*\*[0-9]*\. `garden report [a-z-]*`' "$note") $(grep -c -- '--csv\|--json' "$note") $(grep -c '^## In the PDF' "$note")" \
     "^([5-9]|[1-9][0-9]) [1-9][0-9]* 1$" \
     "docs/dev/log_reports.md recommends the subcommands: each one's question, its filters, its outputs, its place in the PDF"

TODO="#206: built after the maintainer's choices and #154's log"
ok 1 "each accepted subcommand answers its question from the log, with the plan's projection beside it"
ok 1 "each works with a sparse log: what's missing is noted, never an error (rule 9)"
ok 1 "each one's logic is an importable function returning data, with a JSON route (#25, #101)"
unset TODO
