#!/usr/bin/env bash
# Acceptance for #487: send the plan's calendar to a phone or by email, from the window.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0487_send_calendar.t      or   bash tests/acceptance/0487_send_calendar.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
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

api() {
    local method=$1 path=$2 body=${3:-}
    if [ -n "$body" ]; then
        curl -s -X "$method" -H "Content-Type: application/json" -d "$body" "http://127.0.0.1:$port/api/v1$path"
    else
        curl -s -X "$method" "http://127.0.0.1:$port/api/v1$path"
    fi
}

field() {
    python3 -c 'import json, sys; data = json.load(sys.stdin); print(eval(sys.argv[1], {"d": data}))' "$1"
}

plan 8

api POST /gardens/sample '{"kind": "spring"}' >/dev/null
api POST /calendar '{}' >/dev/null
report=$(curl -s "http://127.0.0.1:$port/report")

offered=$(echo "$report" | grep -o "<button onclick='emailCalendar()'>Email it</button>\|<button onclick='showCalendarFolder()'>Show the folder</button>" | wc -l)
is "$offered" "2" \
   "Next to Make the calendar, the Report page offers each way to send it that this computer can do, and says why one it can't is missing"

emails=$(cd "$code" && python3 -m unittest tests.unit.test_send_calendar.SendCalendarTest.test_on_linux_the_mail_program_opens_with_the_calendar_attached tests.unit.test_send_calendar.SendCalendarTest.test_on_windows_outlook_opens_a_message_with_it_attached 2>&1 | tail -1)
is "$emails" "OK" \
   "Email it: opens your mail program with a new message and the .ics attached (Linux: xdg-email --attach; Windows and macOS: their own ways), for you to address and send"
# By hand: click Email it; your mail program opens a new message with garden_plan_2027.ics attached.

skip "To my phone: whichever way Q1 picks; the phone's calendar imports it: email it to yourself is the way today; the phone app's sync comes next"

tells=$(echo "$report" | grep -c "To a phone: email it to yourself, and tap the attachment there.")
is "$tells" "1" \
   "Each way says where the file went or what to do next on the phone; nothing is sent anywhere without the gardener pressing Send"

described=$(api GET /openapi.json | field '"post" in d["paths"]["/api/v1/calendar/email"]')
is "$described" "True" \
   "Each route is in /api/v1/openapi.json, with a test"

soon=$(echo "$report" | grep -o "<button disabled>[^<]* (coming soon)</button>" | wc -l)
is "$soon" "3" \
   "A way not built yet is shown labeled \"coming soon\", never as if it worked"

sylpheed=$(cd "$code" && python3 -c '
from unittest import mock
from garden import report_window
with mock.patch("shutil.which", return_value="/usr/bin/sylpheed"):
    print(" ".join(report_window.linux_mail_command("/tmp/plan.ics", "calendar", default_handler="sylpheed.desktop")))')
is "$sylpheed" "sylpheed --compose mailto:?subject=calendar --attach /tmp/plan.ics" \
   "Email it attaches the .ics in Sylpheed and Claws Mail too, which ignore xdg-email's attachment and take their own --attach (@hesco, in chat, 2026-12-21 21:00)"

no_app_said=$(cd "$code" && python3 -c '
import os, sys
from unittest import mock
from garden import report_window
with mock.patch.object(report_window, "installed_default_app", return_value=False), \
        mock.patch.object(report_window.sys, "platform", "linux"):
    try:
        report_window.open_in_viewer(sys.argv[1], "calendar", mime_type="text/calendar")
    except Exception as error:
        said = str(error)
print(all(part in said for part in ("no calendar app here opens it", "Show the folder", "Email it")))' "$(api POST /calendar '{}' | field 'd["path"]')")
is "$no_app_said" "True" \
   "Open in my calendar app says so when no calendar app here opens the file, naming where it's saved and the ways that need none: Show the folder, Email it (@hesco, in chat, 2027-01-01 17:42)"
# By hand, on a desktop with no calendar app: click Open in my calendar app; the page says so, in place of silence.
