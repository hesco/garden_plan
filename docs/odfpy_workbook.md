# Writing the workbook without LibreOffice (#13): design note

Status: **proposal, for the maintainer's decision.** The spike code is `garden/odsformula.py`, tested in
`tests/test_odsformula.py`.

## Why
`garden report build` no longer needs LibreOffice (#56). After that, LibreOffice and python3-uno are needed only by
`garden sheet build`, `sheet pull` and `sheet template`. They are the heaviest install on Debian and the hardest one on
macOS and Windows (#25). LibreOffice was always the prototype, and the database plus `garden/model` are now the
source of truth. Writing the .ods directly would take it off the required list.

## What `sheet build` asks of UNO today (`garden/sheet.py: build`)
| Step | UNO call | Without UNO |
|---|---|---|
| Copy the template | file copy | same |
| Grow or shrink a table to the number of rows | `copyRange`, `removeByIndex` | copy the prototype `<table:table-row>` and shift its formulas (`odsformula.shift_formula`) |
| Write input values (numbers, dates, text) | `setValue`, `setString` | set `office:value-type`, `office:value` / `office:date-value`, `<text:p>` |
| Orange italic for estimates (rule 8) | `CharColor`, `CharPosture` | an automatic cell style, `garden-estimate`, added once to content.xml |
| `pair_check` ranges, draft highlight, status list | formula text, conditional format, validation | rewrite the formula text and the `calcext:conditional-format` / `table:content-validation` ranges |
| Build stamp | user-defined document property | `<meta:user-defined>` in meta.xml |
| Recalculate | `calculateAll` | **not needed:** see below |
| Row heights | `OptimalHeight` | `style:use-optimal-row-height="true"` on the row style |

`sheet pull` only *reads* the workbook, through `garden/odsread.py` (the standard library), so it needs no UNO
already.

## What the spike found
1. **Formula rows really are shifted copies.** On the frozen 2027 workbook, every Plantings formula cell up to row
   243 (over 10,000 cells) and every Varieties formula cell equals its column's first formula with the relative row
   numbers moved. No formula uses INDIRECT or OFFSET, so all references can be found in the text. The tests check
   both.
2. **~~LibreOffice recalculates a file another program wrote.~~ Corrected in phase 2: it does not.** The spike's
   one-cell file was recalculated, but the real workbook is not: LibreOffice's setting "Recalculation on File Load"
   for ODF files saved by other programs defaults to "Never recalculate", and it trusts stored results. A formula with
   no stored result is calculated only when something reads it on its own, so ranges (SUM, SUMIFS) over such cells
   read 0. **So the writer stores every formula's result, calculated by `garden/model`** (`garden/odsresults.py`):
   the file reads right in LibreOffice, in previewers and in `odsread`, with no recalculation.
3. **Three tables are fixed blocks, not row tables:** the Budget, Weekly and Market Prices summary blocks. The
   template keeps them as they are; only the data tables that `sheet build` already resizes are touched.
4. **Two fixture oddities, both harmless today:**
   - Plantings rows 244–247 have `pair_check` ranges ending at row 247, not 243. `sheet build` rewrites those ranges,
     so built workbooks are consistent.
   - Seed costs uses 28.3495 grams per ounce in rows 5–16 and 28.349523 from row 17 on. The difference is under one
     part per million. A rebuild from the prototype row would make the rows agree.

## Options
- **A. Keep UNO** (today). No work, but the heavy dependency stays.
- **B. Direct ODF writer for `sheet build`** (recommended). Edit the template's content.xml and meta.xml with the
  standard library (`zipfile`, `xml.etree`); odfpy is optional here, because a writer that keeps the template's own
  XML keeps its styles, charts, conditional formats and the GardenPairs macro untouched. UNO becomes optional: it is
  kept for `sheet template`, which makes a new template from a hand-edited workbook, a rare maintainer task.
- **C. Generate the whole workbook from Python** (formulas from the model). This is the most work, and it is undone
  by #25 anyway: once the GUI shows the model's numbers, the workbook is an export, and an export could carry values
  only.

## Proposed phases (option B)
1. `garden/odsformula.py`: formula shifting and reading (this PR).
2. `garden/odswrite.py`: resize a table (copy or remove rows, shift formulas), write values, apply the estimate
   style. Test: build from the fixture with both writers and compare every cell value after LibreOffice opens each
   (the same data, not pixels).
3. Conditional formats, validation, pair_check ranges, build stamp. Same comparison test.
4. `sheet build --writer odf|uno`, with odf the default once the comparison passes on the user's 25.2 and on CI
   (#45). `garden doctor` stops listing LibreOffice as required and shows it as optional, for opening the workbook.
5. One release later, drop the UNO writer, as #56 phase 6 does for the report.

## Status
- **Decided 2026-12-07: option B.** The spreadsheet stays a way to make and read planning decisions; LibreOffice
  and UNO become optional.
- **Phase 1** (#89): this note, `garden/odsformula.py`.
- **Phase 2**: `garden/odswrite.py` (the writer) and `garden/odsresults.py` (stored results from the model);
  `sheet build --writer odf`. On the fixture, every cell equals LibreOffice's build except Plantings row 22 on
  LibreOffice 24 (its rounding of 31.5) and the four leftover rows, which the writer removes. Building takes about
  1.5 s, against 17 s with LibreOffice.
- **Phase 3**: the status dropdown (validation), the draft highlight (conditional format), formats stretched to the
  rows other sheets read; all three match LibreOffice's build. Rows keep the template's "optimal height" flag.
- **Phase 4**: `--writer auto` is odf; `garden doctor` lists LibreOffice as optional.
- **Phase 5**: one release later, drop the UNO writer.
- The Seed costs constant is made consistent by any rebuild (the prototype row's 28.349523 reaches every row).
