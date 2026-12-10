#!/usr/bin/env bash
# Acceptance for #165: the docs describe garden as it is (one `garden` command, the office suite optional); how it got
# here moves to docs/development_history.md; the scripts/seed_ingest.py wrapper is gone.
# Reads the files of the code folder garden runs from; runs `garden doctor` once, in a throwaway HOME and virtualenv.
#   prove tests/acceptance/165_docs_as_it_is.t      or   bash tests/acceptance/165_docs_as_it_is.t
# By hand: read docs/install.md, docs/getting_started.md and Usage.md as a new user would: nothing says you need
# LibreOffice, and nothing describes an older way of working.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
history="$code/docs/development_history.md"
user_docs="$code/README.md $code/docs/install.md $code/docs/getting_started.md $code/docs/principles.md"

plan 14

ok "$([ -f "$history" ] && echo 0 || echo 1)" "docs/development_history.md exists"
is "$(grep -c '(development_history.md)' "$code/docs/architecture.md")" 1 "and docs/architecture.md links it"
like "$(tr '\n' ' ' < "$history")" "From the workbook and its scripts to the .garden. command.*How the .garden. command came to be" \
     "it holds the history moved out of Usage.md and docs/architecture.md"
is "$(cat $user_docs | grep -c '^ *sudo apt install.*libreoffice-calc')" 0 "the user docs' install commands don't install LibreOffice (only the optional workbook's paragraph names it)"
like "$(tr '\n' ' ' < "$code/docs/install.md")" "[Oo]ptional" "and the workbook is described as optional"
is "$(grep -c '(replaces:\|came to be\|^## .*Mapping' "$code/Usage.md")" 0 "Usage.md has no '(replaces: ...)' notes and no history section"
is "$(ls "$code/scripts/seed_ingest.py" 2>/dev/null; grep -rln --exclude-dir=__pycache__ 'scripts/seed_ingest\.py\|seed_ingest\.py fetch' "$code"/*.md "$code"/docs/*.md \
        "$code"/scripts "$code"/tests "$code"/garden 2>/dev/null | grep -v 'development_history\.md\|165_docs_as_it_is\.t')" "" \
   "scripts/seed_ingest.py is gone, and no doc, script, test or code points to it"

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
python3 -m venv --without-pip "$work/venv"
doctor=$(cd "$work" && HOME="$work" PYTHONPATH="$code" "$work/venv/bin/python" -m garden doctor --quick 2>&1)
like "$doctor" "WARN  the virtualenv cannot see system packages" "garden doctor warns, not fails, on a virtualenv without system packages"
like "$(tr '\n' ' ' < "$code/CONTRIBUTING.md")" "needs LibreOffice and python3-uno.*legacy_report_values_2027.json. \(needs Chromium and pdftotext\)" \
     "CONTRIBUTING.md: acceptance_report.sh's sheet half needs LibreOffice, its report half Chromium and pdftotext"
is "$(cd "$code" && git grep -l -i -E '\b(colours?|coloured|behaviours?|labelled|labelling|honou?red|honours?|centre|metres?|licences?|judgement|catalogues?|grey)\b' \
        -- '*.md' '*.txt' '*.t' '.github/*' ':!HANDOFF.md' ':!docs/issues' ':!tests/acceptance/165_docs_as_it_is.t' | tr '\n' ' ')" "" \
   "the docs and tests use US spellings (history files apart: HANDOFF.md, docs/issues/)"
ok "$([ -f "$code/docs/colors.md" ] && [ ! -e "$code/docs/colours.md" ] && echo 0 || echo 1)" "the colors page is docs/colors.md"
like "$(cat "$code/docs/getting_started.md")" "to disable or choose your own, see \[docs/colors.md\]" \
     "getting_started.md: to disable or choose your own colors, see docs/colors.md"
like "$(sed -n '/^## Entering data/,/^## Contents/p' "$code/README.md" | tr '\n' ' ')" \
     "garden plant enable VARIETY .*garden sheet build .*garden sheet pull .*garden report build .*bags_to_plant" \
     "README.md's 'Entering data': plant enable, sheet build, sheet pull, report build, and bags_to_plant"
like "$(sed -n '/Status: alpha/,/^$/p' "$code/README.md" | tr '\n' ' ')" \
     "most useful for container gardeners, though we are planning changes to better accommodate those who grow in garden beds" \
     "README's status: most useful for container gardeners; beds, rows and other spaces are planned (#7)"
# GARDEN_COLORS, and the earlier GARDEN_COLOURS still read: 50_colour.t.
# fetch_photos.py is removed (not wrapped) by #77; 29_images.t checks that there.
