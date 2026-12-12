"""price_column.py FILE VARIETY [NEW]: print (or set) a variety's wholesale_price_usd in a market_prices.csv (0151_upgrade.t)."""
import csv, io, sys
path, variety = sys.argv[1], sys.argv[2]
rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
column = rows[0].index("wholesale_price_usd")
for row in rows[1:]:
    if row[1] == variety:
        if len(sys.argv) > 3:
            row[column] = sys.argv[3]
        else:
            print(row[column])
if len(sys.argv) > 3:
    out = io.StringIO(); csv.writer(out, lineterminator="\n").writerows(rows)
    open(path, "w", encoding="utf-8", newline="").write(out.getvalue())
