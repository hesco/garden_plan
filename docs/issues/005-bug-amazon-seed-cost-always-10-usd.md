# Bug: Amazon entries in seed_costs show $10.00 regardless of the real price
Labels: bug, seed

Seen with several Amazon products (e.g. B07CRSDH11, B08L4NDSH3, B08XPQXFJF): the parsed price_usd was 10.00 for all. The maintainer corrected the rows by hand.
- Find where the default/placeholder is coming from (likely a fallback or a wrong JSON-LD/price field).
- Marketplace pages need `--name`; also check seed_count and usd_per_1000_seeds for the same rows.
- Add saved-page fixtures (JSON/HTML kept out of the repo, minimal excerpts in tests) and a test asserting the price.
- Never emit a price when none was parsed; leave it blank and flag it.
Saved pages are in seed_ingest/amazon-com-*.html (formerly seed_ingest_example/).
