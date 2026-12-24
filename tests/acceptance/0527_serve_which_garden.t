#!/usr/bin/env bash
# Acceptance for #527: garden serve says at start which garden it serves; with no plan where it looked, it warns, says
# what to do, and serves the Gardens page instead of a traceback per page.
#   prove tests/acceptance/0527_serve_which_garden.t      or   bash tests/acceptance/0527_serve_which_garden.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
command -v curl >/dev/null || { echo "1..0 # SKIP no curl"; exit 0; }

tmp=$(mktemp -d)
trap 'pkill -f "garden serve --port 8872" 2>/dev/null; rm -rf "$tmp"' EXIT
export HOME="$tmp/home"
mkdir -p "$HOME" "$tmp/empty"
unset GARDEN_HOME GARDEN_OPEN

plan 4

(cd "$tmp/empty" && "$GARDEN" serve --port 8872 > "$tmp/serve.out" 2> "$tmp/serve.err" &)
sleep 3
status=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8872/weeks)
pkill -f "garden serve --port 8872"
sleep 1

like "$(cat "$tmp/serve.out")" "WARN No plan at .*Opening the Gardens page.*garden gardens open NAME.*--data-dir" \
     "With no plan where it looked, garden serve says so and what to do (cd into your garden, garden gardens open NAME, or --data-dir)"

is "$status $(grep -c Traceback "$tmp/serve.err")" "200 0" \
   "and serves the Gardens page of a first run (#352) instead of a traceback per page"

"$GARDEN" init --name backyard --postal 66044 --non-interactive -y -q >/dev/null 2>&1
backyard="$HOME/Documents/garden_plans/backyard"
(cd "$backyard" && "$GARDEN" data import-ods "$here/../fixtures/garden_plan_2027.ods" -y -q >/dev/null 2>&1)
(cd "$backyard" && "$GARDEN" serve --port 8872 > "$tmp/serve2.out" 2>&1 &)
sleep 3
pkill -f "garden serve --port 8872"
like "$(head -1 "$tmp/serve2.out")" "^Serving the garden in $backyard \\(garden.toml in $backyard\\)\\.$" \
     "garden serve says at start which garden it serves and why (its folder, and how it was chosen)"


mkdir -p "$tmp/garden-try-999/code" "$tmp/garden-try-999/garden"
mkdir -p "$tmp/try-home"
refused=$(cd "$tmp/garden-try-999/code" && HOME="$tmp/try-home" GARDEN_TRY_FOLDER="$tmp/garden-try-999" timeout 10 "$GARDEN" serve --port 8872 2>&1)
status=$?
like "$status $refused" '^1 garden: no plan at .*in a try shell, start garden serve from the try garden, not from here\. cd "\$GARDEN_TRY_FOLDER/garden"' \
     "In a try shell, garden serve started outside the try garden stops at once with an error saying to cd \"\$GARDEN_TRY_FOLDER/garden\", before any page can fail (@hesco, in chat, 2026-12-23 21:45)"

# By hand: docs/dev/recovery.md's entry for the traceback (#524, on cli_client) names the new message.
