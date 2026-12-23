#!/usr/bin/env bash
# Acceptance for #288: garden docs PAGE, by name or path. One test per checkbox, worded as the box is.
#   prove tests/acceptance/0288_docs_page.t      or   bash tests/acceptance/0288_docs_page.t
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one); output goes to a pipe, so pages print as text.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

throwaway_home=$(mktemp -d)
trap 'rm -rf "${throwaway_home:?}"' EXIT
docs() { HOME="$throwaway_home" "$GARDEN" docs "$@" 2>&1 | cat; }
first_line() { docs "$@" | head -1; }

plan 7

is "$(first_line getting_started)" "# Try garden out for the first time" \
   "By name: garden docs getting_started opens docs/app/getting_started.md"

is "$(first_line app/getting_started) | $(first_line docs/app/getting_started) | $(first_line read dev/recovery.md)" \
   "# Try garden out for the first time | # Try garden out for the first time | # Recovery: getting back on your feet, and cleaning up" \
   "By path: garden docs app/getting_started opens the same page; so does docs/app/getting_started"

is "$(first_line getting_started.md) | $(first_line Getting-Started) | $(first_line "getting started")" \
   "# Try garden out for the first time | # Try garden out for the first time | # Try garden out for the first time" \
   "Forgiving: with or without .md; any letter case; a hyphen or a space for the underscore"

ambiguous=$(cd "$code" && python3 -m unittest tests.unit.test_docs_page.ResolvePageTest.test_more_than_one_match_lists_them_and_opens_none 2>&1 | tail -1)
is "$ambiguous" "OK" \
   "More than one match: garden lists the pages that match, with their paths, and opens none"

suggested=$(docs recovry | tr "\n" " ")
like "$suggested" "no page is called recovry\. The closest:.*garden docs read dev/recovery" \
     "No match: garden says so, and suggests the closest page names; never a bare argparse error"

is "$(first_line) | $(first_line app) | $(first_line dev) | $(docs --list | head -1)" \
   "# garden's documentation | # Using garden | # Developing garden | Using garden" \
   "Sections still work: garden docs, garden docs app, garden docs dev and --list are unchanged"

api=$(cd "$code" && python3 -c 'from garden import docs_read; path, matches = docs_read.resolve_page("recovery"); print(path.endswith("docs/dev/recovery.md"), matches)')
is "$api" "True []" \
   "For the API: an importable function resolves a name to a page (or the matches)"
