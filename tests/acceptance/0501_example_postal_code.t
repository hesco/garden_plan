#!/usr/bin/env bash
# Acceptance for #501: examples and fixtures use the example site's postal code (66044, #169).
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0501_example_postal_code.t      or   bash tests/acceptance/0501_example_postal_code.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 3

lookups=$(cd "$code" && git grep -h -o "garden site lookup [0-9][0-9]*" -- docs/app docs/dev/Package.md | sort -u | tr '\n' ' ')
is "$lookups" "garden site lookup 66044 " \
   "The install docs and docs/dev/Package.md look up the example site's postal code, 66044"

locations=$(cd "$code" && git grep -l "Delivering to" -- seed_ingest_example | wc -l)
parsed=$(cd "$code" && python3 -m unittest tests.unit.test_seed 2>&1 | tail -1)
is "$locations $parsed" "0 OK" \
   "The saved seed-vendor pages carry no delivery location, and still parse to the same records"

others=$(grep -o "lookup [0-9][0-9][0-9][0-9][0-9]\|--postal [0-9][0-9][0-9][0-9][0-9]" "$here/0214_site_reanchor.t" | grep -v 96813 | wc -l)
example=$(grep -c "^example_postal=66044$" "$here/0214_site_reanchor.t")
others="$others $example"
is "$others" "0 1" \
   "0214_site_reanchor.t looks up the example site's postal code and reads its zone and frost dates from the tables, rather than expecting another place's"
