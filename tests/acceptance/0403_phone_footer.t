#!/usr/bin/env bash
# #403: a three-line footer on every page of the phone app, and lines a build adds from outside the repository.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}

phone_test() {
    (cd "$code/phone" && TOGA_BACKEND=toga_dummy "$python" -m pytest -q -p no:cacheprovider tests/test_app.py -k "$1" 2>&1 | tail -1)
}

plan 6

if ! "$python" -c "import pytest, toga" 2>/dev/null; then
    for count in 1 2 3; do
        skip "pytest and toga aren't installed for $python (pip install pytest toga-core toga-dummy)"
    done
else
    like "$(phone_test "every_page_ends_with")" "^9 passed" \
         "Every page of the phone app ends with a three-line footer, below everything else, with space above it: what garden is, a way to share appreciation, where to ask, suggest or report"
    like "$(phone_test "footer_links_open")" "^1 passed" \
         "The appreciation and feedback lines open their pages when tapped"
    like "$(phone_test "a_build_adds_footer_lines")" "^1 passed" \
         "The extra lines show on every page, below the three"
fi

ignored=$(cd "$code" && git check-ignore phone/src/garden_phone/resources/footer_extra.txt)
is "$ignored" "phone/src/garden_phone/resources/footer_extra.txt" \
   "A build can add lines to the footer from a file that is not in the repository (resources/footer_extra.txt, git-ignored)"

like "$(tr '\n' ' ' <"$code/.github/workflows/phone_android.yml")" "GARDEN_FOOTER_EXTRA: \\$\\{\\{ vars.GARDEN_FOOTER_EXTRA \\}\\}.*footer_extra.txt" \
     "On GitHub Actions (or Jenkins), the GARDEN_FOOTER_EXTRA variable adds them"

tracked=$(cd "$code" && git ls-files phone/src/garden_phone/resources | grep -c footer_extra)
is "$tracked" "0" "Without that file or variable, the footer is the three lines; nothing personal is in the repository"
