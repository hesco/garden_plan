#!/usr/bin/env bash
# Acceptance for #477: a vendor's pack sizes that share one label are each a packet of their own.
# One test per checkbox in the ticket's "Anticipated acceptance tests", worded as the box is.
#   prove tests/acceptance/0477_pack_sizes.t      or   bash tests/acceptance/0477_pack_sizes.t
here=$(cd "$(dirname "$0")" && pwd)
. "$here/tap.sh"
code=$(cd "$here/../.." && pwd)

plan 3

# Napoli's packets as garden ships them (data/seeds/costs.csv), and what 150 seeds buy.
napoli=$(cd "$code" && python3 -c '
import csv
from garden.model import shopping
with open("data/seeds/costs.csv", newline="", encoding="utf-8") as costs_file:
    costs = [row for row in csv.DictReader(costs_file) if row["variety"] == "Napoli"]
packets = shopping.latest_packets(costs)["Napoli"]
chosen, cost, note = shopping.cheapest_packets(150, packets)
print(len(packets), [(count, int(packet["seed_count"])) for count, packet in chosen], cost)')
is "$napoli" "5 [(1, 750)] 7.15" \
   "A vendor's pack sizes with the same label are all kept: the Napoli line buys one 750-seed packet (\$7.15) for a backyard plan"

newest=$(cd "$code" && python3 -m unittest tests.unit.test_shopping.PackSizesTest.test_the_newest_observation_of_each_size_still_wins 2>&1 | tail -1)
is "$newest" "OK" \
   "The newest observation of each size still wins over an older one of the same size"

# The 2027 fixture's seed lines, totals and Budget peaks were compared before and after the change: no difference.
# The model's own tests hold the Budget and the shopping list to the fixture.
fixture=$(cd "$code" && python3 -m unittest tests.unit.test_shopping tests.unit.test_model tests.unit.test_compare_report_values 2>&1 | tail -1)
is "$fixture" "OK" \
   "The 2027 fixture's report and Budget numbers don't change (rule 2), or each change is listed and explained"
