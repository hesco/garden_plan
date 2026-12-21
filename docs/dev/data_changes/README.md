# Changes to garden's shipped data

Each change to `data/` that adds or corrects reference data (varieties, planting templates, provenance) is made by a
script here, named for its ticket, so it can be read, reviewed and run again (rule 1). A script loads the shipped text
into a scratch database, makes its change, gives new rows their short codes (`garden data codes --assign --system`),
and dumps the text back over `data/`.

| Script | Ticket | What it does |
|---|---|---|
| `0286_add_crops.py` | #286 | Adds 16 crops the planting calendars rely on (peas, beans, turnips, radishes, chard, the cabbage family, leeks, parsnips, winter squash, eggplant, cantaloupe, corn salad, rhubarb), with their sources |
| `0292_melon_windows.py` | #292 | Melon's names (melon, muskmelon, honeydew, Cucumis melo …) find the cantaloupe row; a start-indoors window beside its direct sowing |
| `0382_seed_order_2027.py` | #382 | @hesco's 2027 seed order by catalog number: Baker Creek's SSQ116 crookneck, SQ112 Butternut-Waltham, SQ300 Warsaw Pasta, SQ191 Honeynut, SSQ120 Black Beauty zucchini (the other 13 of the order, and Johnny's four, were shipped already) |
| `0436_palm_beach_good_king_henry.py` | #436 | Palm Beach Seed Company as a vendor of Good King Henry: its Etsy listing's price, and its packet's growing facts |
| `0438_outsidepride_winter_purslane.py` | #438 | Outsidepride's Winter Purslane (item 19096), as Claytonia 'Winter Purslane': it's miner's lettuce, not a purslane |
| `0440_gaeas_blessing_giant_winter_spinach.py` | #440 | Gaea's Blessing Seeds as a vendor; Giant Winter Spinach's depth, spacing and days to sprout from its packet |
| `0450_gaeas_blessing_tropical_fruit.py` | #450 | Two new crops, dragon fruit and passion fruit, with their windows (started indoors, into the bag four weeks after the last frost); Gaea's Blessing's seed of each |

Run from the repository's root: `python3 docs/dev/data_changes/0286_add_crops.py`. A script stops when its rows are
already there.
