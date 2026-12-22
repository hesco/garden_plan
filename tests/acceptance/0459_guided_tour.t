#!/usr/bin/env bash
# Acceptance for #459: the guided tour of the desktop window.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0459_guided_tour.t      or   bash tests/acceptance/0459_guided_tour.t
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

plan 9

page() {
    curl -s "http://127.0.0.1:$port$1"
}

gardens_before=$(page /gardens | grep -o "data-first-run='[01]'")
api POST /gardens/sample '{"kind": "spring"}' >/dev/null
gardens_after=$(page /gardens | grep -o "data-first-run='[01]'")
starts=$(page /gardens | grep -c 'if (firstRun()) startTour(); else window.location.href = "/";')
is "$gardens_before $gardens_after $starts" "data-first-run='1' data-first-run='0' 2" \
   "On the first run, after the garden is made (from a sample or empty, #352), the tour starts by itself. Every later run starts without it."

missing=$(PYTHONPATH="$code" python3 -c '
import subprocess, sys
from garden import tour
port = sys.argv[1]
for step in tour.STEPS:
    page = subprocess.run(["curl", "-s", "http://127.0.0.1:%s%s" % (port, step["page"])], capture_output=True, text=True).stdout
    if step["target"] and ("id=\x27%s\x27" % step["target"]) not in page.replace("\"", "\x27"):
        print(step["title"])
' "$port")
is "$missing" "" \
   "It's a few short steps, each pointing at the real page: what the plan feeds and when, by week; finding a crop and setting its bags; the shopping list; the report. Each step is short: a few sentences at most."

pages=$(PYTHONPATH="$code" python3 -c 'from garden import tour; print(" ".join(sorted({s["page"] for s in tour.STEPS})))')
is "$pages" "/ /feedback /gardens /glossary /journal /report /shop /weeks" \
   "... the steps cover by week, finding a crop and its bags, the shopping list and the report"

labels=$(PYTHONPATH="$code" python3 -c 'from garden import tour; print(tour.LABELS["skip"], "/", tour.LABELS["done"])')
is "$labels" "Skip the tour / Done" \
   "Each step can be skipped, and the whole tour closed, at any time. Closing it never loses anything. (the window test below clicks through)"

menu=$(page /shop | grep -c 'onclick="startTour(); return false;">Take the tour</a>')
is "$menu" "1" \
   "The Help menu has \"Take the tour\" to start it again. (in the window's menu, until there is a Help menu)"

remote=$(page "/?tour=0" | grep -c '<script src=\|<link [^>]*href="http')
is "$remote" "0" \
   "The tour works offline, from what the app ships (rule 9), and never blocks the page under it."

spread=$(grep -c "Welcome to garden-plan\", \"text\"\|What it feeds, week by week" "$code/garden/webview.py")
is "$spread" "0" \
   "Its words are in one file, ready for translation later (#297)."

if ! python3 -c "import playwright.sync_api" 2>/dev/null; then
    skip "A window test (#335) walks through the tour: Playwright is not installed"
else
    walked=$(python3 - "$port" <<'WALK'
import sys
from playwright.sync_api import sync_playwright
port = sys.argv[1]
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("http://127.0.0.1:%s/?tour=0" % port)
    unpointed = []
    while True:
        page.wait_for_selector(".tour")
        title = page.inner_text(".tour h2")
        step_number = int(page.url.split("tour=")[1])
        if step_number > 0 and page.locator(".tour-target").count() != 1:
            unpointed.append(title)
        forward = page.locator(".tour-buttons button", has_text="Next")
        if forward.count() == 0:
            page.locator(".tour-buttons button", has_text="Done").click()
            page.wait_for_timeout(800)
            break
        forward.click()
        page.wait_for_url("**tour=%d" % (step_number + 1))
    print(step_number + 1, unpointed, page.locator(".tour").count(), errors)
    browser.close()
WALK
)
    steps=$(PYTHONPATH="$code" python3 -c 'from garden import tour; print(len(tour.STEPS))')
    is "$walked" "$steps [] 0 []" \
       "A window test (#335) walks through the tour and checks each step points at something on its page."
fi

api POST /gardens '{"name": "backyard"}' >/dev/null
started=$(api POST /tour/start '{}' | field '(d["switched"], d["from"], d["to"].startswith("Sample: "))')
back=$(api POST /tour/end '{"back_to": "backyard"}' | field 'd["back_to"]')
is "$started $back" "(True, 'backyard', True) backyard" \
   "Take the tour on your own garden switches the window to a sample garden, leaving yours as it is, and shows yours again when the tour ends (@hesco, in chat, 2026-12-21 16:53)"
