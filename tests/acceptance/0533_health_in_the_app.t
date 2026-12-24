#!/usr/bin/env bash
# Acceptance for #533: in the desktop app, the Health page checks what the app uses, not a developer's checkout; from
# the command line, garden doctor checks everything as before. The app is stood in for by GARDEN_DESKTOP_APP=1, which
# its launcher sets.
#   prove tests/acceptance/0533_health_in_the_app.t      or   bash tests/acceptance/0533_health_in_the_app.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home"
mkdir -p "$HOME"
unset GARDEN_HOME GARDEN_OPEN

plan 5

in_app=$(GARDEN_DESKTOP_APP=1 "$GARDEN" doctor --quick 2>&1)
from_the_command_line=$(env -u GARDEN_DESKTOP_APP "$GARDEN" doctor --quick 2>&1)

checkout_only=$(echo "$in_app" | grep -c -E "virtualenv|installed in this environment|git not found|LibreOffice|python3-uno|Playwright|docs viewer|garden gardens open")
own_python=$(echo "$in_app" | grep -c "the desktop app's own Python")
is "$checkout_only $own_python" "0 1" \
   "In the desktop app (Windows or the .deb), the Health page checks no virtualenv, no install in an environment, no git, no LibreOffice or python3-uno, no Playwright, no docs viewer and no shell rc file: one line says the app carries its own Python and libraries"

is "$(echo "$in_app" | grep -c "text dump differs")" "0" \
   "In the desktop app, the text dump's age is not a warning (the app keeps the database; garden save writes the text)"

like "$(echo "$in_app" | tr '\n' ' ')" "dulwich.*report modules: pypdf.*matplotlib|report modules: pypdf.*matplotlib.*dulwich" \
     "The checks a grower can act on stay: the garden and its data, the database, garden data check, history, the report's libraries (matplotlib, pypdf)"

like "$(grep -c -- "--collect-all dulwich" "$code/desktop/build_windows.sh")" "^1$" \
     "The Windows build carries dulwich, so the plan's history is kept and Health says so"
# By hand, on Windows: Reports, Health (Alt-R H) says "dulwich …: the plan's history is kept after every change".

like "$(echo "$from_the_command_line" | tr '\n' ' ')" "virtualenv" \
     "From the command line, garden doctor checks everything as before"
