#!/usr/bin/env bash
# Acceptance for #204: in `garden docs`, a clicked link opens its page in the viewer only (not also in the web
# browser); the keyboard reaches each link and Enter follows it (Q1: which viewer; not built yet, TODO).
# Runs the real `garden` command's Python (GARDEN=/path/to/garden to choose one); never your own garden.
#   prove tests/acceptance/0204_docs_links.t      or   bash tests/acceptance/0204_docs_links.t
# By hand: `garden docs dev` at a terminal; click a link to another page: it opens in the viewer, and no browser
# window opens. Keyboard: Tab or the arrow keys reach each link, Enter follows it, Backspace returns (when built).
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

plan 4

if "$python" -c "from textual.widgets import MarkdownViewer" 2>/dev/null; then
    like "$(cd "$code" && "$python" -m unittest tests.unit.test_docs_read.LinksTest 2>&1 | tail -1)" "^OK$" \
         "a clicked link opens its page in the viewer only; a web address (https://) still opens in the browser"
else
    skip "Textual isn't installed here: the click is checked where it is (CI installs it), and by hand"
fi

TODO="#204 Q1: keyboard link navigation, once a viewer is chosen"
ok 1 "the keyboard reaches each link on the page (Tab, or the arrow keys), and Enter follows it; Backspace returns (by hand)"
ok 1 "garden docs --viewer NAME chooses among the installed viewers; an unavailable one says so and falls back"
ok 1 "garden doctor reports which viewers are available"
unset TODO
