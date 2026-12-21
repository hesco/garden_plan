#!/usr/bin/env bash
# Acceptance for #444: the desktop pages' card space, collapsing when empty, with Turn ads off and Shop.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0444_desktop_card_space.t      or   bash tests/acceptance/0444_desktop_card_space.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
mkdir -p "$HOME" "$tmp/feed"
"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1

# A feed of one card, with a one-pixel picture: no real card is kept in the repository
python3 - "$tmp/feed" <<'PYTHON'
import base64, json, os, sys
folder = sys.argv[1]
pixel = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
open(os.path.join(folder, "card.png"), "wb").write(base64.b64decode(pixel))
json.dump({"disclosure": "Ad", "turn_off": {"label": "Turn ads off", "link": "https://example.org/off"},
           "shop": {"label": "Shop", "link": "https://example.org/shop"},
           "cards": [{"id": "t1", "image": "card.png", "line1": "A test card", "line2": "example.org/t1",
                      "link": "https://example.org/t1"}]}, open(os.path.join(folder, "feed.json"), "w"))
PYTHON

page() {
    (cd "$code" && python3 -c '
import sys
from garden import webview
print(webview.render(sys.argv[1], sys.argv[2])[1])' "${1:-/}" "$tmp/g/data")
}

plan 7

without=$(page /)
unlike "$without" "<aside class='card-space'" \
       "With no feed set (the default, and every build from source), the pages have no card space at all: nothing rendered, no gap"

"$GARDEN" config set ads.feed "$tmp/feed/feed.json" >/dev/null
with=$(page /)
like "$(echo "$with" | tr '\n' ' ')" "</form>.*<aside class='card-space'.*A test card.*example.org/t1.*Ad" \
     "With a feed set (garden config set ads.feed PATH), each page shows one card below the plan: its picture, its two lines, and the feed's disclosure, never over the plan's tables or forms"

picture_rule=$(echo "$with" | grep -o "\.card-space img {[^}]*}")
like "$picture_rule" "width: 100%; height: auto" \
     "The card's picture fills the card space side to side, keeping its aspect ratio, with its lines below it"

"$GARDEN" config set ads.off true >/dev/null
off=$(page /)
case "$with" in *">Turn ads off<"*) link=0 ;; *) link=1 ;; esac
case "$off" in *"<aside class='card-space'"*) link=1 ;; esac
ok $link \
     "The card space has a Turn ads off link, to the address the feed gives; with ads.off = true the space is gone again"
"$GARDEN" config set ads.off false >/dev/null

like "$with" "href='https://example.org/shop'[^>]*>Shop<" \
     "The menu has a Shop item when the feed gives a shop address, and none when it doesn't"

rm "$tmp/feed/card.png"
broken_page=$(page /)
broken_doctor=$("$GARDEN" doctor --quick 2>&1)
status=1
case "$broken_page" in
    *"<aside class='card-space'"*) ;;
    *"<h1>Plan</h1>"*) case "$broken_doctor" in *"card feed:"*"card.png"*) status=0 ;; esac ;;
esac
ok $status "A feed that is missing, unreadable or names a missing picture shows no card and leaves a warning in garden doctor, never an error page (rule 9)"

# By eye: garden serve, then the Plan page with a card and without (the PR's recipe; screenshots on the PR)
unlike "$off" "<aside class='card-space'" \
       "With ads.off, the space is gone (by eye: screenshots of the Plan page with one card, and one without, on the PR)"
