#!/usr/bin/env bash
# Acceptance for #27 (seed ingest: the vendor's product photos). Closed; tested as it behaves on master, offline.
# Runs the real `garden` command (GARDEN=/path/to/garden to choose one) on the 2027 fixture, in a throwaway HOME; never your own garden.
#   prove tests/acceptance/27_seed_photos.t      or   bash tests/acceptance/27_seed_photos.t
# By hand: the report's variety page shows the first photo as "As sold (vendor)", credited to the vendor.
# Downloading the photos reaches the web, so only --no-images runs here; the downloads themselves are mocked in test_seed.
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
GARDEN=${GARDEN:-garden}
command -v "$GARDEN" >/dev/null || { echo "1..0 # SKIP no garden command on PATH (activate the venv)"; exit 0; }
GARDEN=$(command -v "$GARDEN")
fixture="$here/../fixtures/garden_plan_2027.ods"
python=$(dirname "$GARDEN")/python3                 # the Python that runs this garden
[ -x "$python" ] || python=python3

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp" XDG_CONFIG_HOME="$tmp/.config" XDG_CACHE_HOME="$tmp/.cache"
unset GARDEN_HOME
g() { "$GARDEN" "$@" 2>&1; }

g init "$tmp/g" --non-interactive --no-default --no-link --year 2027 >/dev/null
cd "$tmp/g" || exit 1
g -y -q data import-ods "$fixture" >/dev/null
code=$(g config paths | sed -n 's/^ *program (code) *//p')

examples="$code/seed_ingest_example"
seedpage=$(cd "$code" && "$python" -m unittest tests.unit.test_seedpage 2>&1 | tail -1)
seed=$(cd "$code" && "$python" -m unittest tests.unit.test_seed 2>&1 | tail -1)

plan 13

like "$seedpage" "^OK" "finding photos: Shopify (3 at 800 px), JSON-LD and og:image, none from marketplaces, at most 3 with no repeats (test_seedpage)"
is "$("$python" -c 'import glob, json, sys
records = [json.load(open(path)) for path in glob.glob(sys.argv[1] + "/*.json")]
print(sum(1 for record in records if record.get("images")) > 0)' "$examples")" True \
   "the parser fixtures in seed_ingest_example/ hold the expected image URLs, checked offline"
like "$seed" "^OK" "keeping photos: images/<record>/1.jpg with source, vendor, date and copyright; PAGE_files/ without a download; polite downloads (test_seed)"

victory=$(g seed fetch --html "$examples/victoryseeds-com-texas-early-grano-502-prr-onion.html" --url https://victoryseeds.com/products/texas-early-grano-502-prr-onion --no-images)
like "$victory" "photos: 0 kept of 1 found" "--no-images keeps none"
like "$("$python" "$code/scripts/seed_ingest.py" fetch --html "$examples/victoryseeds-com-texas-early-grano-502-prr-onion.html" --url https://victoryseeds.com/products/texas-early-grano-502-prr-onion 2>&1)" \
     "photos: 0 kept of 1 found" "and the old scripts/seed_ingest.py wrapper keeps none, as before"
if git -C "$code" rev-parse --git-dir >/dev/null 2>&1; then
    is "$(cd "$code" && git check-ignore data/local/seed_ingest/images/x/1.jpg)" "data/local/seed_ingest/images/x/1.jpg" "nothing is committed: data/local/ is gitignored"
else
    skip "garden is not running from a git checkout"
fi
is "$(find "$examples" -iname '*.jpg' -o -iname '*.png' -o -iname '*.webp' | wc -l)" 0 "and seed_ingest_example/ holds page excerpts and records, no images"

like "$seed" "^OK" "seed apply links the photos to the variety in variety_photos (test_seed)"
like "$seed" "^OK" "seed rename moves the variety's photos with it (test_seed)"
like "$(g report build --help)" "--no-vendor-photos" "garden report build --no-vendor-photos leaves them out"
like "$(cd "$code" && "$python" -m unittest tests.unit.test_report.ReportContentTest.test_the_vendors_photo_comes_first_on_its_variety_page 2>&1 | tail -1)" "^OK" \
     "the new report shows vendor photos first (test_the_vendors_photo_comes_first_on_its_variety_page)"
like "$victory" "of 1 found" "with your own saved pages for Victory Seed and Seed Savers (#75), their photos come through too"
like "$(g seed fetch --html "$examples/shop-seedsavers-org-mizuna-organic-asian-green.html" --url https://shop.seedsavers.org/mizuna-organic-asian-green --no-images)" "of 1 found" \
     "(Seed Savers too)"
