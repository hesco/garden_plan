#!/usr/bin/env bash
# Acceptance for #165: the docs describe garden as it is (one `garden` command, the office suite optional); how it got
# here moves to docs/dev/development_history.md; the scripts/seed_ingest.py wrapper is gone.
# Reads the files of the code folder garden runs from; runs `garden doctor` once, in a throwaway HOME and virtualenv.
#   prove tests/acceptance/0165_docs_as_it_is.t      or   bash tests/acceptance/0165_docs_as_it_is.t
# By hand: read docs/app/install.md, docs/app/getting_started.md and docs/app/Usage.md as a new user would: nothing says you need
# LibreOffice, and nothing describes an older way of working.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
history="$code/docs/dev/development_history.md"
user_docs="$code/README.md $code/docs/app/install.md $code/docs/app/getting_started.md $code/docs/dev/principles.md"

plan 14

ok "$([ -f "$history" ] && echo 0 || echo 1)" "docs/dev/development_history.md exists"
is "$(grep -c '(development_history.md)' "$code/docs/dev/architecture.md")" 1 "and docs/dev/architecture.md links it"
like "$(tr '\n' ' ' < "$history")" "From the workbook and its scripts to the .garden. command.*How the .garden. command came to be" \
     "it holds the history moved out of docs/app/Usage.md and docs/dev/architecture.md"
is "$(cat $user_docs | grep -c '^ *sudo apt install.*libreoffice-calc')" 0 "the user docs' install commands don't install LibreOffice (only the optional workbook's paragraph names it)"
like "$(tr '\n' ' ' < "$code/docs/app/install.md")" "[Oo]ptional" "and the workbook is described as optional"
is "$(grep -c '(replaces:\|came to be\|^## .*Mapping' "$code/docs/app/Usage.md")" 0 "docs/app/Usage.md has no '(replaces: ...)' notes and no history section"
is "$(ls "$code/scripts/seed_ingest.py" 2>/dev/null; grep -rln --exclude-dir=__pycache__ 'scripts/seed_ingest\.py\|seed_ingest\.py fetch' "$code"/*.md "$code"/docs/*.md \
        "$code"/scripts "$code"/tests "$code"/garden 2>/dev/null | grep -v 'development_history\.md\|0165_docs_as_it_is\.t')" "" \
   "scripts/seed_ingest.py is gone, and no doc, script, test or code points to it"

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
python3 -m venv --without-pip "$work/venv"
doctor=$(cd "$work" && HOME="$work" PYTHONPATH="$code" "$work/venv/bin/python" -m garden doctor --quick 2>&1)
like "$doctor" "WARN  the virtualenv cannot see system packages" "garden doctor warns, not fails, on a virtualenv without system packages"
like "$(tr '\n' ' ' < "$code/docs/CONTRIBUTING.md")" "needs LibreOffice and python3-uno.*legacy_report_values_2027.json. \(needs Chromium and pdftotext\)" \
     "docs/CONTRIBUTING.md: acceptance_report.sh's sheet half needs LibreOffice, its report half Chromium and pdftotext"
is "$(cd "$code" && git grep -i -E '\b(colours?|coloured|behaviours?|labelled|labelling|honou?red|honours?|centre|metres?|licences?|judgement|catalogues?|grey)\b' \
        -- '*.md' '*.txt' '*.t' '.github/*' ':!.claude/HANDOFF.md' ':!docs/dev/issues' ':!tests/acceptance/0165_docs_as_it_is.t' \
        | grep -v -i 'garden.of.coloured.lights' | cut -d: -f1 | sort -u | tr '\n' ' ')" "" \
   "the docs and tests use US spellings (history files apart: .claude/HANDOFF.md, docs/dev/issues/; a proper name, the game Garden of Coloured Lights (#224), as it is)"
ok "$([ -f "$code/docs/app/colors.md" ] && [ ! -e "$code/docs/colours.md" ] && echo 0 || echo 1)" "the colors page is docs/app/colors.md"
like "$(cat "$code/docs/app/getting_started.md")" "to disable or choose your own, see \[docs/app/colors.md\]" \
     "getting_started.md: to disable or choose your own colors, see docs/app/colors.md"
like "$(sed -n '/^## Entering data/,/^## Contents/p' "$code/README.md" | tr '\n' ' ')" \
     "garden plant enable VARIETY .*garden sheet build .*garden sheet pull .*garden report build .*bags_to_plant" \
     "README.md's 'Entering data': plant enable, sheet build, sheet pull, report build, and bags_to_plant"
like "$(sed -n '/Status: alpha/,/^$/p' "$code/README.md" | tr '\n' ' ')" \
     "most useful for container gardeners, though we are planning changes to better accommodate those who grow in garden beds" \
     "README's status: most useful for container gardeners; beds, rows and other spaces are planned (#7)"
# GARDEN_COLORS, and the earlier GARDEN_COLOURS still read: 0050_colour.t.
# fetch_photos.py is removed (not wrapped) by #77; 0029_images.t checks that there.
