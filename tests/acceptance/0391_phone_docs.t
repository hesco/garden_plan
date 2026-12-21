#!/usr/bin/env bash
# #391: all the docs in the phone app, behind an index for phone users, read with no network.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0391_phone_docs.t      or   bash tests/acceptance/0391_phone_docs.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
python=${PYTHON:-python3}
build_python=${BUILD_PYTHON:-python3}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

phone_test() {
    (cd "$code/phone" && TOGA_BACKEND=toga_dummy "$python" -m pytest -q -p no:cacheprovider tests/test_app.py -k "$1" 2>&1 | tail -1)
}

plan 7

if ! "$build_python" -c "import markdown" 2>/dev/null; then
    for count in 1 2 3 4 5; do
        skip "Python's markdown isn't installed for $build_python (pip install markdown; Debian: python3-markdown)"
    done
else
    "$build_python" "$code/phone/tools/build_docs.py" --out "$tmp/built" >/dev/null
    index=$(tr '\n' ' ' <"$tmp/built/app/phone/INDEX.html")

    like "$index" "For the phone first.*install_phone.html.*desktop_explained.html.*Everything else.*Using garden.*Growing science.*Developing garden" \
         "The menu's Documentation opens an index made for the phone: first the pages a phone user needs most (installing, logging, syncing, the wish list), then every other .md in docs/, by section"

    missing=""
    for page in $(cd "$code/docs" && find . -name '*.md' | sed 's,^\./,,' | grep -v -e '^dev/issues/' -e '^app/templates/' -e '^dev/data_changes/'); do
        [ -f "$tmp/built/${page%.md}.html" ] || missing="$missing $page"
    done
    broken=$(cd "$tmp/built" && for page in $(find . -name '*.html'); do
        grep -o 'href="[^"#:]*\.html' "$page" | sed 's/^href="//' | while read -r target; do
            [ -f "$(dirname "$page")/$target" ] || echo "$page -> $target"
        done
    done)
    is "missing:$missing broken:$broken" "missing: broken:" \
       "Every .md in docs/ is in the app, read with no network; links between pages work in the app"

    cp -r "$code/docs" "$tmp/docs"
    grep -v "The build lists every other page\|them out of the phone's index" "$code/docs/app/phone/INDEX.md" >"$tmp/docs/app/phone/INDEX.md"
    "$build_python" "$code/phone/tools/build_docs.py" --docs "$tmp/docs" --out "$tmp/culled" >/dev/null
    unlike "$(cat "$tmp/culled/app/phone/INDEX.html")" "Usage.garden.cal.html" \
           "The phone's index is a file in the source tree (docs/app/phone/INDEX.md), so culling it is an edit to one file"

    like "$(tr '\n' ' ' <"$tmp/built/app/phone/INDEX.html")" 'name="viewport" content="width=device-width.*overflow-wrap: break-word.*pre \{[^}]*overflow-x: auto.*table \{[^}]*overflow-x: auto' \
         "A page shows headings, lists, code and tables legibly at the phone's text size (wrapped to the screen; wide code and tables scroll on their own)"

    printf '# A page added today\n\nNew.\n' >"$tmp/docs/app/added_today.md"
    cp "$code/docs/app/phone/INDEX.md" "$tmp/docs/app/phone/INDEX.md"
    "$build_python" "$code/phone/tools/build_docs.py" --docs "$tmp/docs" --out "$tmp/added" >/dev/null
    like "$(cat "$tmp/added/app/phone/INDEX.html")" 'href="../added_today.html">A page added today' \
         "A doc added to docs/ is in the next build without other changes (the build copies them)"
fi

if ! "$python" -c "import pytest, toga" 2>/dev/null; then
    skip "pytest and toga aren't installed for $python (pip install pytest toga-core toga-dummy)"
else
    like "$(phone_test "documentation_opens or without_the_built_documentation")" "^2 passed" \
         "Every page has Back as its first control, and Back returns to the page before"
fi

like "$(tr '\n' ' ' <"$code/.github/workflows/phone_android.yml")" "pip install markdown.*phone/tools/build_docs.py.*briefcase build android" \
     "The Android build puts the documentation in before Briefcase builds the app"

# By hand, on the phone: the pages read legibly, a link opens its page, and Back retraces the links followed.
