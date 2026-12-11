#!/usr/bin/env bash
# Acceptance for #29 (photos and harvest charts; PR #77), as revised for the picked-photo design on #77 (rule 7: you
# pick each photo). Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a
# throwaway HOME; never your own garden.
#   prove tests/acceptance/29_images.t      or   bash tests/acceptance/29_images.t
# Network: `search` and `add` ask Wikimedia Commons. They run only with GARDEN_TEST_NETWORK=1, so CI never depends on
# Commons. By hand only: the report's variety page shows the photo, credited (garden report build, then look).
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
fixture="$here/../fixtures/garden_plan_2027.ods"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
photos="$tmp/g/data/local/photos"
code=$(g config paths | sed -n 's/^ *program (code) *//p')

plan 11

like "$(g images fetch --dry-run)" "Would check the photos of 35 varieties in $photos\." \
     "fetch --dry-run says how many varieties, and where the photos go"
out=$(g images fetch)
like "$out" "^0 of 105 photos present in $photos \(0 downloaded again\)" "fetch reports what's present, and downloads nothing unpicked"
like "$out" "garden images add \"VARIETY\" seedling\|plant\|edible https://commons.wikimedia.org/wiki/File:" \
     "fetch says how to pick the rest"

if [ "${GARDEN_TEST_NETWORK:-}" = 1 ]; then
    found=$(g images search "Kale (variety TBD)" plant)
    like "$found" "https://commons.wikimedia.org/wiki/File:" "search lists open-license Commons candidates (network)"
    page=$(printf '%s\n' "$found" | grep -o 'https://commons.wikimedia.org/wiki/File:[^ ]*' | head -1)
    g images add "Kale (variety TBD)" plant "$page" >/dev/null
    like "$(cat "$photos/credits.json" 2>/dev/null)" '"licen[cs]e"' "add downloads it and records the license in credits.json (network)"
else
    skip "search needs Wikimedia Commons: GARDEN_TEST_NETWORK=1 to run"
    skip "add needs Wikimedia Commons: GARDEN_TEST_NETWORK=1 to run"
fi

like "$(g images add "Kale (variety TBD)" plant https://example.org/kale.jpg)" "give a Wikimedia Commons address for the image: its file page .* or the image itself" \
     "add refuses anything that isn't a Commons address (file page, image or thumbnail), saying what to give"

python=$(dirname "$(command -v "$GARDEN")")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3
kale=$("$python" -c 'from garden.report.content import slug; print(slug("Kale (variety TBD)"))' 2>/dev/null)
[ -n "$kale" ] || diag "could not import garden with $python to name the photo folder; the next two tests will fail"
folder="$photos/${kale:-cannot-name-the-folder}"
mkdir -p "$folder" && printf 'my own photo' > "$folder/plant.jpg"
like "$(g images fetch)" "^1 of 105 photos present" "a photo you put there yourself counts as present"
is "$(cat "$folder/plant.jpg")" "my own photo" "and is never replaced"

like "$(g images charts)" "Wrote 35 chart\(s\) into $tmp/g/data/local/out/images\." "charts: one per enabled variety"
is "$(ls "$tmp/g/data/local/out/images" | wc -l)" 35 "35 chart files"

if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    is "$(cd "$code" && git ls-files scripts/fetch_photos.py; git grep -h 'scripts/fetch_photos.py' -- ':!docs/dev/issues' ':!.claude/HANDOFF.md' \
         ':!docs/dev/development_history.md' ':!tests/acceptance/29_images.t' ':!tests/acceptance/165_docs_as_it_is.t' | grep -v 'replaced')" "" \
       "scripts/fetch_photos.py is gone (no wrapper), and no doc tells you to run it (only that garden images replaced it)"
else
    skip "not a git checkout (an installed package)"
fi
