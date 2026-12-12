#!/usr/bin/env bash
# Acceptance for #184: docs/ split by audience: docs/app/ (using garden), docs/ag_science/ (the growing science),
# docs/dev/ (contributor and design notes), each with a README.md index. Moved once, with #175.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one), in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0184_docs_by_audience.t      or   bash tests/acceptance/0184_docs_by_audience.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
python=$(dirname "$GARDEN")/python3
[ -x "$python" ] || python=python3
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME

plan 6

is "$(cd "$code/docs" && ls app/install.md app/getting_started.md app/Usage.md ag_science/winter.md ag_science/soil_temp.md \
      dev/principles.md dev/architecture.md dev/development_history.md dev/issues 2>&1 >/dev/null)" "" \
   "docs/ is split by audience: the application (app/), growing science (ag_science/), contributor and design notes (dev/)"
is "$(cd "$code/docs" && ls *.md | tr '\n' ' ')" "CONTRIBUTING.md INDEX.md " \
   "(nothing else left loose in docs/: the library's index, and CONTRIBUTING.md where GitHub finds it)"

if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    like "$(git -C "$code" log --follow --format=%h -- docs/ag_science/winter.md | wc -l)" "^ *([2-9]|[1-9][0-9]+)$" \
         "moved with git mv, so history follows (git log --follow docs/ag_science/winter.md)"
else
    skip "not a git checkout: no history to follow"
fi
like "$(cd "$code" && "$python" -c "from garden import docs_read; u, b = docs_read.unreachable_and_broken(); print(len(u), len(b), b[:3])")" "^0 0 " \
     "every link from docs/INDEX.md resolves, and every page is reached (0175_root_markdown.t checks the rest)"

copy="$tmp/code"
mkdir -p "$copy"
(cd "$code" && tar cf - --exclude=.git --exclude='__pycache__' --exclude='data/local' --exclude='data/zones' garden docs .claude README.md) \
    | (cd "$copy" && tar xf -)
rm "$copy/docs/app/Usage.garden.cal.md"
like "$(cd "$tmp" && PYTHONPATH="$copy" "$python" -m garden docs rebuild 2>&1)" "wrote $copy/docs/app/Usage\.garden\.cal\.md" \
     "garden docs rebuild writes the Usage pages to their new folder, docs/app/"

unlisted=$(cd "$code/docs" && for folder in app ag_science dev; do
    for page in "$folder"/*.md; do
        name=$(basename "$page")
        case "$name" in README.md|Usage.garden.*.md|Usage.options.md) continue ;; esac   # the command pages: through Usage.md
        grep -q "]($name" "$folder/README.md" || echo "$page"
    done
done)
is "$unlisted" "" "each folder has a short index, README.md, linking its pages"
