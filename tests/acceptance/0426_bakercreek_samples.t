#!/usr/bin/env bash
# Acceptance for #426: the free samples Baker Creek sent with @hesco's 2027 order, in garden's shipped data.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0426_bakercreek_samples.t      or   bash tests/acceptance/0426_bakercreek_samples.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
data="$code/data"

# variety | catalog number | record
samples="Bok Choy 'Hedou Tiny'|OR159|rareseeds-com-bok-choy-hedou-tiny
Tomato 'Wooly Kate Yellow'|TS173|rareseeds-com-tomato-wooly-kate
Mizuna 'Benigoromo'|OR181|rareseeds-com-mizuna-seeds-benigoromo"

plan 5

missing=""
missing_records=""
not_researched=""
while IFS='|' read -r variety number record; do
    grep -qF ",$variety" "$data/crops/codes.csv" || missing="$missing $number(code)"
    grep -F ",$variety,Baker Creek Heirloom Seeds,$number," "$data/seeds/costs.csv" | grep -q ",2026-12-20," \
        || grep -F ",$variety,Baker Creek Heirloom Seeds,$number," "$data/seeds/costs.csv" | grep -q "2026-12-20" \
        || missing="$missing $number(cost)"
    grep -q "\"retrieved\": \"2026-12-20\"" "$data/seeds/records/$record.json" 2>/dev/null \
        && grep -q "\"source_url\": \"https://www.rareseeds.com/products/" "$data/seeds/records/$record.json" \
        || missing_records="$missing_records $record"
    grep -F ",$variety," "$data/crops/varieties.csv" | grep -q "vendor listing (rareseeds.com, 2026-12-20); unlisted fields" \
        || not_researched="$not_researched $number"
done <<< "$samples"

is "${missing:-none}" "none" \
   "Each of OR159 (Bok choy 'Hedou Tiny'), TS173 (Tomato 'Wooly Kate Yellow') and OR181 (Mizuna 'Benigoromo') is a variety in data/crops with a short code, and a dated price from Baker Creek in data/seeds/costs.csv under its SKU"

is "${missing_records:-none}" "none" \
   "Each has its product record in data/seeds/records/, saying what the page showed and when"

estimates=$(grep -c "Bok Choy 'Hedou Tiny'.*estimate\|Tomato 'Wooly Kate Yellow'.*estimate\|Mizuna 'Benigoromo'.*estimate" "$data/crops/provenance.csv")
like "${not_researched:-none} estimates:$estimates" "^none estimates:[1-9]" \
     "The page's values are researched; what the page didn't give is inherited from the crop's generic row and marked as an estimate (rule 8)"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r "$code/data" "$tmp/before"
again=$(cd "$code" && python3 docs/dev/data_changes/0426_bakercreek_samples_2027.py 2>&1 | tail -1)
changed=$(diff -rq "$tmp/before" "$code/data" -x local | head -3)
like "$again ${changed:-unchanged}" "added 0: nothing new unchanged" "Running the data-change script again changes nothing"

# The report: tests/acceptance_report.sh builds it and compares it with the approved one (it needs matplotlib).
if python3 -c "import matplotlib" 2>/dev/null; then
    report=$(cd "$code" && bash tests/acceptance_report.sh 2>&1 | tail -1)
    like "$report" "PASS" "The report builds as before (tests/acceptance_report.sh)"
else
    skip "matplotlib isn't installed, so the report can't be built here"
fi
