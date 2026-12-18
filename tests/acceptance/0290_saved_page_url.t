#!/usr/bin/env bash
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
code=$(cd "$here/../.." && pwd)

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache" XDG_DOCUMENTS_DIR="$tmp/Documents"
unset GARDEN_HOME GARDEN_OPEN GARDEN_OPEN_NAME
g() { (cd "$tmp" && "$GARDEN" "$@" 2>&1 </dev/null); }

plan 6

g init sp --non-interactive --no-link >/dev/null
data="$tmp/Documents/garden_plans/sp/data"
url=https://www.rareseeds.com/products/arugula-wild-rocket

# A shipped parser fixture, as a browser would save it: with the "saved from url=" line, and without it
page="$tmp/Arugula Wild Rocket.html"
plain="$tmp/Arugula, no address.html"
{
    printf '<!-- saved from url=(%04d)%s -->\n' "${#url}" "$url"
    cat "$code/seed_ingest_example/rareseeds-com-arugula-wild-rocket.html"
} > "$page"
cp "$code/seed_ingest_example/rareseeds-com-arugula-wild-rocket.html" "$plain"

like "$(g --data-dir "$data" seed fetch "$url" --html "$plain" --no-images | tr '\n' ' ')" \
     "not downloading it.*vendor: Baker Creek Heirloom Seeds \(rareseeds.com\)" \
     "garden seed add URL --html PAGE uses URL as the page's address, the same as --url URL"

like "$(g --data-dir "$data" seed fetch --html "$page" --no-images | tr '\n' ' ')" \
     "says it came from $url.*vendor: Baker Creek Heirloom Seeds \(rareseeds.com\)" \
     "With neither, the address is taken from the page's own \"saved from url=\" line, when it has one"

applied=$(g --data-dir "$data" seed add --html "$plain" --name "Arugula 'Test'" --no-images --yes)
like "$applied" "warning: Baker Creek Heirloom Seeds is already a vendor.*Matched by name" \
     "A vendor already in the table under the same name is matched by name when the domain is unknown, with a warning"
unlike "$applied" "Traceback|IntegrityError" "... no traceback"

like "$(g --data-dir "$data" seed fetch https://other.example/x --html "$plain" --url "$url")" \
     "--url $url and https://other.example/x both name the page" \
     "Two different URLs for one --html page: a clear message naming both, not a guess"

missing=$(g --data-dir "$data" seed add --html "$tmp/Downloads/not-saved-yet.html" --url "$url" --no-images --yes)
like "$missing" "--html $tmp/Downloads/not-saved-yet.html: no such file" \
     "A --html page that isn't there: a clear message naming it, not a traceback"

# ---------------------------------------------------------------------------------------------------------------------
# Acceptance for #290: a page saved from a browser keeps the address it came from. One test per checkbox in the
# ticket's "Anticipated acceptance tests", worded as the box is. Runs the real `garden` command in a throwaway HOME.
#   prove tests/acceptance/0290_saved_page_url.t
# ---------------------------------------------------------------------------------------------------------------------
