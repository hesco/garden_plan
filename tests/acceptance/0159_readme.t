#!/usr/bin/env bash
# Acceptance for #159: a short README (purpose, then a table of contents), one page per topic. Reads the files of the
# code folder garden runs from; runs nothing else and writes nothing.
#   prove tests/acceptance/0159_readme.t      or   bash tests/acceptance/0159_readme.t
# By hand: read README.md on GitHub as a first-time visitor, and follow each link.
# By hand, once, in PR #160's recipe: "nothing the old README said is lost", every line of
# refs/tags/0.52.0:README.md found in the new pages. Not kept here: later edits to those pages would fail it for the
# wrong reason.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
readme="$code/README.md"

plan 7

like "$(wc -l < "$readme")" "^ *[1-4][0-9]$" "README.md is short (under 50 lines)"
like "$(sed -n '1,12p' "$readme" | tr '\n' ' ')" "helps you plan a container garden of grow bags.*Status: alpha" "it says what garden is for, and its status"
is "$(grep -c '^| [A-Z].* | \[' "$readme")" 11 "then a table of contents: one page per topic (eleven since #222)"
missing=""
for link in $(grep -o '](\([^)#]*\))' "$readme" | sed 's/^](//; s/)$//' | grep -v '^https\?:'); do
    [ -f "$code/$link" ] || missing="$missing $link"
done
is "$missing" "" "every local link in README.md resolves to a file in the repository"
is "$(grep '^| [A-Z]' "$readme" | grep -v 'Topic' | sed -E 's/^\| [^|]+ \| \[[^]]+\]\(([^)]+)\) \| \[read on GitHub\]\(https:\/\/github\.com\/hesco\/garden_plan\/blob\/master\/([^)]+)\) \|$/\1=\2/' | awk -F= '$1 != $2' | wc -l)" 0 \
   "and each topic has a 'read on GitHub' link to the same file"
is "$(for topic in 'Install garden' 'Development principles' 'Try garden out for the first time' 'Command line usage' \
          'Architecture and file layout' 'Growing through winter: why plants slow down, and how garden models it' \
          'Contributing to development and testing' 'Offering feedback' 'Contributing financially' \
          'The whole library, by audience (`garden docs` opens it)'; do
          grep -cF "| $topic |" "$readme"; done | tr -d '\n')" 1111111111 \
   "the topics: install, principles, first try, usage, architecture, winter (#179), contributing, feedback, funding, the library (#193)"
TODO="#163: a way to support garden financially"
like "$(cat "$code/docs/app/funding.md")" "Sponsor|Liberapay|Open Collective|Ko-fi" "the funding page says how to give"
