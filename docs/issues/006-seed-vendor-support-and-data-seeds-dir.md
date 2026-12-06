# Seed ingest: promote seed_ingest_example to data/seeds, keep facts not pages, extend vendors
Labels: seed, data

- Move the heirloom seed-sharing vendors from `seed_ingest_example/` into `data/seeds/` as JSON/CSV (vendors, varieties, dated cost observations). Only facts and dates, no saved vendor HTML (about 200k lines; terms-of-service and size).
- Fixtures for parser tests keep minimal excerpts, not whole pages.
- Per-vendor parser plus fixture test; each reported failure becomes a vendor fix.
- Current coverage: Shopify `.js`, JSON-LD, Demandware swatches, quick-facts blocks, text offers, seeds/lb estimates; sessions with retry/backoff and robots.txt. No browser disguise or bot-protection evasion.
- Live vendor fetches were never tested outside saved pages: collect failures as issues.
