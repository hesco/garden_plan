#!/usr/bin/env bash
# Acceptance for #442: garden seed fetch downloads only from known vendors; --new-vendor adds one.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0442_seed_fetch_vendors.t      or   bash tests/acceptance/0442_seed_fetch_vendors.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d)
server_pid=""
trap '[ -n "$server_pid" ] && kill "$server_pid" 2>/dev/null; rm -rf "$tmp"' EXIT

export HOME="$tmp/home" XDG_CONFIG_HOME="$tmp/home/.config" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset GARDEN_HOME GARDEN_OPEN
mkdir -p "$HOME" "$tmp/www"
"$GARDEN" init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null 2>&1
cd "$tmp/g" || exit 1

# A seed vendor's page served from this machine: a site no garden knows yet
page=$(ls "$code"/seed_ingest_example/*.html | head -1)
cp "$page" "$tmp/www/product.html"
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd "$tmp/www" && exec python3 -m http.server "$port" --bind 127.0.0.1 >/dev/null 2>&1) &
server_pid=$!
sleep 1
local_page="http://127.0.0.1:$port/product.html"
records="$tmp/g/data/local/seed_ingest"

plan 6

unknown=$("$GARDEN" seed fetch https://example.com/kale 2>&1)
status=$?
like "$status $(echo "$unknown" | tr "\n" " ")" "^1 .*example.com is not among your seed vendors, so nothing was downloaded.*garden seed fetch --new-vendor https://example.com/kale" \
     "seed fetch URL for a site not in the garden's vendors downloads nothing, and says how to add it: garden seed fetch --new-vendor URL"

"$GARDEN" seed fetch --new-vendor --no-images --sleep 0 "$local_page" >/dev/null 2>&1
record=$(ls "$records"/127-0-0-1-*.json 2>/dev/null | head -1)
"$GARDEN" seed apply --name "Kale 'Test'" "$record" >/dev/null 2>&1
rm -f "$records"/*
again=$("$GARDEN" seed fetch --no-images --sleep 0 "$local_page" 2>&1)
like "$again" "Next: check the records" \
     "With --new-vendor, the page is read as before; applying it adds the vendor, after which plain seed fetch takes that site"

# no network here: the rule itself, as seed fetch uses it
python_check=$(cd "$code" && python3 -c '
from garden import seed
known = {"rareseeds.com"}
print(seed.unknown_vendor_urls(["https://www.rareseeds.com/products/kale", "https://rareseeds.com/x"], known))')
is "$python_check" "[]" \
   "A known vendor's address (www. or not) is read as before"

saved=$("$GARDEN" seed fetch --no-images --html "$tmp/www/product.html" --url https://not-a-vendor.example/kale 2>&1)
like "$saved" "Next: check the records" \
     "--html PAGE (a page saved from a browser) is read whatever its address: nothing is downloaded"

added=$("$GARDEN" seed add https://example.com/kale 2>&1)
like "$added" "example.com is not among your seed vendors" \
     "garden seed add follows the same rule"

api=$(cd "$code" && python3 -c '
from unittest import mock
from garden import seed, seed_fetch
with mock.patch.object(seed, "fetch_records") as fetch_records:
    try:
        seed_fetch.fetch(["http://127.0.0.1:8765/api/v1/doctor"], "/records", vendor_domains={"rareseeds.com"})
    except seed_fetch.GardenError:
        print("refused", fetch_records.called)')
is "$api" "refused False" \
   "The importable function (seed_fetch.fetch) takes the known vendors and new_vendor, so a server built on it (POST /seeds/read, #105) can leave new_vendor off"
