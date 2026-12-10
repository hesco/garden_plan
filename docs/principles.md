# Development principles

[Back to the README](../README.md)

What garden is for shapes how it's built. These are the project's standing expectations; a pull request that breaks
one needs a good reason, said plainly in its description.

## What the tool promises the gardener

1. **It helps, it never blocks.** A grower tests ideas about feeding themselves months ahead, with details still
   undecided. Every feature works with what it has and gets more precise as blanks are filled in. A planting shows in
   the projections the moment it's enabled. Missing details become warnings and reminders, never refusals or gates:
   "warn and remind, not refuse and frustrate".
2. **Your data is yours, as text.** The plan is sorted CSV/JSON that diffs cleanly in git; the database, the workbook
   and the PDF are generated from it. Nothing is locked in.
3. **Nothing you entered is overwritten.** Your edits to varieties and settings, your seed-packet research and your
   in-ground plantings survive every rebuild.
4. **Estimates are labelled.** Every value carries its provenance: researched, estimated or yours. Estimated or
   inherited values are shown orange italic; an estimate is never presented as research.
5. **Dates are accurate, and looked up.** Frost dates, seasons and facts come from sources, not memory.
6. **New plantings start disabled** (0 bags), so trying a variety never changes the plan by surprise.

## How the code is kept

7. **Every change is a reproducible script, applied in place.** No hand-edited outputs.
8. **Never regress earlier work.** Charts, titles, layout, columns and the Weekly and Budget numbers stay as they
   were; a change is checked against them before and after.
9. **Open source and light.** Python, with open-source dependencies only (pypdf, matplotlib, Playwright for the
   report). No office suite: the workbook is an optional view any spreadsheet program can open. Playwright and git
   are optional at run time: without one, garden says what's missing and falls back.
10. **Polite on the web.** It says who it is, respects robots.txt, never disguises a scraper as a browser and never
    evades bot protection. Saved pages (`--html`) are always an option.
11. **Accessible.** Colour is never the only cue, and the default colours are a colour-blind-safe palette
    ([colours](colours.md)).

## Code style

Written for a human reviewer (McConnell, *Code Complete*): descriptive names (`in_bag_date`, `harvest_window_end`, not
`ib`, `hwe`), one idea per line, blank lines between the steps of a function, small functions named for what they do,
and a docstring that says why. `garden/model/` is the reference style.

## Where it's going: an API that can carry a GUI (#25)

A cross-platform desktop app (Linux, macOS, Windows), a phone view and a hosted service are planned on top of this
package. Code written now shouldn't make them harder:
- a command's logic is an importable function that takes plain arguments, returns data and raises `GardenError`;
  prompting happens only in the command layer;
- calculations live in Python, not only as spreadsheet formulas;
- no user-data path is relative to the code, and nothing is Linux-only;
- SQLite is used in short transactions, since another process may have the database open.

## How work is tracked

Every ticket says what the user wants (**User story**), how to see the problem (**Steps to reproduce**) and how
we'll know it's done (**Anticipated acceptance tests**), and those acceptance tests live in the code as
`tests/acceptance/NN_<topic>.t`. A decision only the maintainer can make goes in the ticket's **Questions on Design**.
Every pull request comes with a command-by-command test recipe. Details: [CONTRIBUTING.md](../CONTRIBUTING.md).
