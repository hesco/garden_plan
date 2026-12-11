# garden data: dump, load, migrate, check, import-ods
Labels: cli, data, next

First implementation step of the refactor (#001).

- `dump`: deterministic sorted CSV/JSON per table; `--check` fails if the dump is stale.
- `load [--replace|--merge]`: rebuild `garden.sqlite` from the text.
- `migrate`: apply schema migrations by `user_version`; backup first.
- `check`: duplicate planting keys, unmatched pairs (the 7 half-enabled pairs exist today), missing varieties, orphan costs, placeholder values, impossible dates.
- `import-ods FILE [--dry-run]`: map Varieties, Plantings inputs, Settings, Seed vendors/costs and Local data into the DB; report row counts and anything unmappable. The maintainer's own 2027 workbook is the first fixture.
- Plantings key is `species_variety|planting_id|row_type|planting_number` (unique across the current 239 rows).
- Provenance column on crop values: researched / estimated / user.
Acceptance: import-ods then sheet build reproduces Weekly and Budget numbers of the source workbook exactly.
