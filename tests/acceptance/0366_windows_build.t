#!/usr/bin/env bash
# Acceptance for #366: the desktop app for Windows, and the server log it keeps (@hesco, in chat, 2026-12-22 18:59).
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) in a throwaway HOME; never your own garden.
#   prove tests/acceptance/0366_windows_build.t      or   bash tests/acceptance/0366_windows_build.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }

throwaway_home=$(mktemp -d)
trap 'rm -rf "${throwaway_home:?}"' EXIT
window_code="$code/desktop/src-tauri/src/main.rs"

plan 6

skip "The MSI and NSIS installers build on GitHub's Windows runner, and the frozen server answers with no Python: the desktop Windows installers workflow checks this on every push"

log_lines=$(grep -c -E 'SERVER_LOG|PREVIOUS_SERVER_LOG|app_log_dir|Stdio::from' "$window_code")
ok "$([ "$log_lines" -ge 6 ]; echo $?)" \
   "The desktop app writes its server's messages to garden-server.log in the app's log folder, keeping the run before as garden-server.previous.log"

with_log=$(HOME="$throwaway_home" GARDEN_SERVER_LOG="$throwaway_home/logs/garden-server.log" "$GARDEN" doctor --quick 2>&1)
like "$with_log" "the desktop app's server log: .*garden-server\.log" \
     "garden doctor (and so the Health page) names the server log when the desktop app keeps one"

without_log=$(env -u GARDEN_SERVER_LOG HOME="$throwaway_home" "$GARDEN" doctor --quick 2>&1)
unlike "$without_log" "server log" \
       "garden doctor says nothing of a server log when garden runs without the desktop app"

tied=$(grep -c -E "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;|end_with_this_window\(&child\);" "$window_code")
is "$tied" "2" \
   "When the window ends any way at all (a crash, End task, Close the program), Windows ends garden-server.exe with it, so nothing holds the installer's files"

workflow="$code/.github/workflows/desktop-windows.yml"
pages_checked=$(grep -c -E "every page of the window opens without a bug|for page in / /weeks /shop /journal /seeds /report /history /glossary /doctor /feedback /gardens" "$workflow")
backends=$(grep -c -E "hidden-import matplotlib.backends.backend_(agg|svg|pdf)" "$code/desktop/build_windows.sh")
is "$pages_checked $backends" "2 3" \
   "Every Windows build opens a sample garden and visits every page of the window, failing on a bug page, so Windows-only crashes stop at the build (@hesco, in chat, 2026-12-22 19:29)"

# By hand, on Windows (#470's recipe): install Garden_…_x64-setup.exe, start Garden from the Start menu, pick a
# sample, then find %LOCALAPPDATA%\io.github.hesco.garden\logs\garden-server.log holding the server's messages.
# Then End task on Garden in Task Manager: garden-server goes too.
