# garden sheet: generate the workbook from the DB and pull edits back
Labels: cli, sheet

- `build`: generate the `.ods` (Varieties, Plantings, Settings, Weekly, Budget, charts; seed tabs hidden from print); new rows highlighted.
- `pull`: read only editable columns (bags_to_plant, status, planted_date_actual, notes, overrides) back by planting key. Refuse if the DB changed after the build unless `--force`; `--dry-run` shows each change.
- Pair auto-balance macro works only on non-hidden loads with macros enabled; document that.
- Must reproduce the current workbook's Weekly/Budget values and report exactly.
