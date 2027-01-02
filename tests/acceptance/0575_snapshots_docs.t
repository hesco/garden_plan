#!/usr/bin/env bash
# Acceptance for #575: a page in the library says garden keeps snapshots, not files, and how to go back to one.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove -v tests/acceptance/0575_snapshots_docs.t      or   bash tests/acceptance/0575_snapshots_docs.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
page_file="$code/docs/app/snapshots.md"
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
mkdir -p "$HOME"

port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd "$HOME" && PYTHONPATH="$code" exec python3 "$code/desktop/launcher/garden_desktop.py" "$port" >"$tmp/serve.log" 2>&1) &
server=$!
trap 'kill $server 2>/dev/null; rm -rf "$tmp"' EXIT
for attempt in $(seq 1 50); do
    curl -sf -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 0.2
done

plan 5

covers=0
for heading in "## Your plan is kept as you work" "## A snapshot is a picture of your plan" "## When a snapshot is taken" "## Going back"; do
    grep -qx "$heading" "$page_file" && covers=$((covers + 1))
done
loses=$(grep -c "^Going back never loses anything:" "$page_file")
is "$covers $loses" "4 1" \
   "A page in the library, docs/app/snapshots.md, explains in simple words that garden keeps snapshots, not files: what a snapshot is, when one is kept, how to go back to one, and that going back never loses anything"

simply=$(grep -c "photo album\|you don't need git installed, or any git skills" "$page_file")
is "$(( simply >= 2 ))" "1" \
   "It explains git as if to a five-year-old, only as far as the gardener uses it: a history of the plan, each snapshot a photo in an album, Restore bringing one back; no git skills needed"
# By eye: read it aloud; no word a gardener would need to look up.

curious=$(grep -c "local/history.git\|git --git-dir DATA/local/history.git log -p" "$page_file")
is "$curious" "2" \
   "It says where the history is kept, for the curious, and that git can read it"

linked=$(for index in docs/INDEX.md docs/app/README.md README.md; do
    grep -q "snapshots.md" "$code/$index" && printf "%s " "$index"
done)
is "$linked" "docs/INDEX.md docs/app/README.md README.md " \
   "It is linked from docs/INDEX.md, docs/app/README.md and the README's contents"

curl -s -X POST -H "Content-Type: application/json" -d '{"kind": "spring"}' "http://127.0.0.1:$port/api/v1/gardens/sample" >/dev/null
menu=$(curl -s "http://127.0.0.1:$port/" | grep -c '<a id="nav-snapshots" href="/library/docs/app/snapshots.md">Snapshots</a><kbd>Alt-D N</kbd>')
shown=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/library/docs/app/snapshots.md")
history_link=$(cd "$code" && python3 -c '
from unittest import mock
from garden import history, webview
with mock.patch.object(history, "available", return_value=True), \
        mock.patch.object(history, "entries", return_value=[{"when": 0, "short": "abc12345", "subject": "a change"}]):
    print(webview.history_page("/nowhere").count("docs/app/snapshots.md\x27>What\x27s a snapshot?</a>"))')
is "$menu $shown $history_link" "1 200 1" \
   "The window's Docs menu opens it (Alt-D N: Snapshots), and the History page links to it (\"What's a snapshot?\")"
# By hand: Alt-D then N shows the page in the window; on History, "What's a snapshot?" opens it too.
