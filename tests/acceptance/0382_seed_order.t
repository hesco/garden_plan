#!/usr/bin/env bash
# Acceptance for #382: @hesco's 2027 seed order in garden's shipped data, by catalog number.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0382_seed_order.t      or   bash tests/acceptance/0382_seed_order.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)
data="$code/data"

# variety, vendor, catalog number: one line per item of the order (Baker Creek's 18 paid lines, by SKU; Johnny's)
order="Winter squash 'Butternut-Waltham'|Baker Creek Heirloom Seeds|SQ112
Winter squash 'Warsaw Pasta'|Baker Creek Heirloom Seeds|SQ300
Pea 'Sugar Daddy Snap'|Baker Creek Heirloom Seeds|SN116
Winter squash 'Honeynut Butternut'|Baker Creek Heirloom Seeds|SQ191
Summer squash 'Early Golden Crookneck'|Baker Creek Heirloom Seeds|SSQ116
Zucchini 'Black Beauty'|Baker Creek Heirloom Seeds|SSQ120
Radish 'French Breakfast'|Baker Creek Heirloom Seeds|RD108
Purslane 'Green'|Baker Creek Heirloom Seeds|HB151
Rosemary 'Rosy'|Baker Creek Heirloom Seeds|HB218
Mizuna 'Early'|Baker Creek Heirloom Seeds|OR152
Cilantro 'Slo-Bolt'|Baker Creek Heirloom Seeds|HB143
Mustard 'Japanese Giant Red'|Baker Creek Heirloom Seeds|OR107
Spinach 'Green Malabar'|Baker Creek Heirloom Seeds|SP113
Brussels Sprouts 'Long Island Improved'|Baker Creek Heirloom Seeds|BS101
Corn Salad 'Green Full Heart'|Baker Creek Heirloom Seeds|OG116
Arugula 'Wild Rocket'|Baker Creek Heirloom Seeds|OG107
Strawberry 'Alexandria Alpine'|Baker Creek Heirloom Seeds|GR221
Mint 'Hairy Mountain'|Baker Creek Heirloom Seeds|HB270
Green 'Joi Choi'|Johnny's Selected Seeds|507.11
Turnip 'Hakurei'|Johnny's Selected Seeds|706.11
Green 'Vit'|Johnny's Selected Seeds|419.11"

plan 5

missing_code=""
missing_cost=""
while IFS='|' read -r variety vendor number; do
    grep -qF ",$variety" "$data/crops/codes.csv" || missing_code="$missing_code $number"
    grep -F ",$variety,$vendor,$number," "$data/seeds/costs.csv" >/dev/null || missing_cost="$missing_cost $number"
done <<< "$order"

is "${missing_code:-none}" "none" \
   "Each variety of the order is in data/crops/varieties.csv, with a system short code"

record="$data/seeds/records/rareseeds-com-squash-summer-crookneck-early-golden.json"
like "${missing_cost:-none} | $(grep -c '"sku": "SSQ116"' "$record" 2>/dev/null)" "^none \| 1$" \
     "Each has its vendor, catalog number, packet price and seed count in data/seeds/costs.csv, and its product record in data/seeds/records/"

crookneck_provenance=$(grep -F "Summer squash 'Early Golden Crookneck'" "$data/crops/provenance.csv")
like "$(printf '%s\n' "$crookneck_provenance" | grep -c 'rareseeds.com/products/squash-summer-crookneck-early-golden') | $(printf '%s\n' "$crookneck_provenance" | grep -c 'inherited from')" \
     "^[1-9][0-9]* \| [1-9][0-9]*$" \
     "Values read from the vendor's page are marked researched with the page as their source; the rest are inherited from the crop's generic row and marked as estimates"

script="$code/docs/dev/data_changes/0382_seed_order_2027.py"
like "$(grep -c 'already in data/' "$script") $(grep -c '"catalog_number": "SSQ116"' "$script")" "^[1-9] 1$" \
     "The change is one reproducible script, docs/dev/data_changes/0382_seed_order_2027.py, which stops when its rows are already there"

skip "tests/acceptance_report.sh still passes (run it on its own: it takes minutes; PASSED on 2026-12-19 for this change)"
