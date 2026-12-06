# Refactor: SQLite working store, text dump under data/, generated workbook and PDF
Labels: architecture, refactor

## Problem
The `.ods` workbook is the only source of truth for user data (bags_to_plant, Settings, Varieties edits, seed costs, Local data). It is binary, large, changes often and clutters the repo. About 30% of its structure and none of its data can be rebuilt from the scripts.

## Proposal
- `data/` (committed): shared facts only: crop reference, planting templates, zone profiles, seed vendors/costs. Sorted CSV/JSON, deterministic, diff-able.
- `data/local/` (gitignored): `garden.toml`, `garden.sqlite`, `plan/*.csv` (the user's choices), `seed_ingest/` cache, `out/`.
- SQLite is the working store; `garden data dump` / `load` convert to and from text.
- `.ods` and PDF are generated and gitignored. The spreadsheet is a view plus a small data-entry surface (bags_to_plant, status, planted_date_actual, notes, overrides) pulled back by `garden sheet pull`.
- Schema versioned with `PRAGMA user_version` and migrations.

## Acceptance
- A fresh clone plus `garden data load` reproduces the DB; `garden sheet build` reproduces the workbook; `garden report build` reproduces the PDF.
- Before/after regression: Weekly and Budget values and the report match the current workbook.
- `.ods`, `.sqlite`, PDF no longer tracked.
See Usage.md.
