# Changes to garden's shipped data

Each change to `data/` that adds or corrects reference data (varieties, planting templates, provenance) is made by a
script here, named for its ticket, so it can be read, reviewed and run again (rule 1). A script loads the shipped text
into a scratch database, makes its change, gives new rows their short codes (`garden data codes --assign --system`),
and dumps the text back over `data/`.

| Script | Ticket | What it does |
|---|---|---|
| `0286_add_crops.py` | #286 | Adds 16 crops the planting calendars rely on (peas, beans, turnips, radishes, chard, the cabbage family, leeks, parsnips, winter squash, eggplant, cantaloupe, corn salad, rhubarb), with their sources |
| `0292_melon_windows.py` | #292 | Melon's names (melon, muskmelon, honeydew, Cucumis melo …) find the cantaloupe row; a start-indoors window beside its direct sowing |
| `0382_seed_order_2027.py` | #382 | @hesco's 2027 seed order by catalog number: Baker Creek's Early Golden Crookneck summer squash (SSQ116); Johnny's 507.11, 209G.11, 706.11 and 419.11 were shipped already |

Run from the repository's root: `python3 docs/dev/data_changes/0286_add_crops.py`. A script stops when its rows are
already there.
