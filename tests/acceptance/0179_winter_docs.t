#!/usr/bin/env bash
# Acceptance for #179: docs/ag_science/winter.md, why plants slow down in winter and how garden models it, for growers, with
# sources. Reads the files of the code folder garden runs from; runs nothing else and writes nothing.
#   prove tests/acceptance/0179_winter_docs.t      or   bash tests/acceptance/0179_winter_docs.t
# By hand: read docs/ag_science/winter.md as a grower would; follow each endnote's link (they point outside, so no test fetches them).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page="$code/docs/ag_science/winter.md"

plan 9

ok "$([ -f "$page" ] && echo 0 || echo 1)" "docs/ag_science/winter.md exists"
text=$(tr '\n' ' ' < "$page" 2>/dev/null)
like "$text" "Persephone.*daily light integral.*growing degree days.*Harrington.*How garden models it today" \
     "it explains day length (the Persephone period), light (DLI), degree days, soil temperature and germination, and garden's model"
like "$text" "Light and temperature together.*mixed" "and how light and temperature combine, and that the evidence is mixed"
like "$text" "34° N.*45° N" "with examples by latitude (34° N and 45° N)"
is "$(grep -c -i -w -E 'you|your|yours' "$page")" 0 "written in the third person: no 'you' or 'your'"
notes=$(grep -c '^\[\^[0-9]*\]:' "$page")
like "$notes" "^1[0-9]$" "every claim from research has an endnote with its citation ($notes notes)"
linked_notes=$(awk '/^\[\^[0-9]+\]:/ { if (note && link) n++; note = 1; link = 0 } /https:\/\// { link = 1 } END { if (note && link) n++; print n }' "$page")
like "$linked_notes" "^1[0-9]$" "endnotes link the work, or a secondary source, when online ($linked_notes of $notes)"
like "$text" "#180.*#181.*#182.*#183" "it names what's planned: soil-temperature readings (#180, #181), public data (#182), a better model (#183)"
linked=$(grep -rl --include='*.md' '](\([./a-z_]*/\)\{0,1\}winter\.md)' "$code/README.md" "$code/docs" 2>/dev/null | grep -v '/docs/dev/issues/' | wc -l)
like "$linked" "^([3-9]|[1-9][0-9])$" "linked from the README and at least two other pages ($linked pages)"
