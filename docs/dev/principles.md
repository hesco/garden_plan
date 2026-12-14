# Development principles

[Back to the README](../../README.md)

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
4. **Estimates are labeled.** Every value carries its provenance: researched, estimated or yours. Estimated or
   inherited values are shown orange italic; an estimate is never presented as research.
5. **Dates are accurate, and looked up.** Frost dates, seasons and facts come from sources, not memory.
6. **New plantings start disabled** (0 bags), so trying a variety never changes the plan by surprise.
7. **It is honest about what it doesn't know.** See below.

## What we know, and what we don't

How a plant grows through the year depends on at least three things together: the length of the day, the temperature
of the soil and the air, and the biology of the variety itself. garden's projections are built from the work of the
researchers who have measured these things (their papers are cited where garden uses them, as in
[Growing through winter](../ag_science/winter.md)), and its business logic aims to apply the best agricultural research available to
each of them.

Its models are still much simpler than the plants. It doesn't use the hours of daylight as a stand-in for the
temperatures they partly cause: light and temperature are separate inputs, each with its own effect. Where garden
estimates, it says so. Where the research is thin, mixed, or made for another climate than yours, the docs say that too.

In the maintainer's words (2026-12-10): we should acknowledge what we do not know, the work of researchers who have
taught us what we pretend to know, the fallibility of human understanding of the Creation, and the weaknesses of our
model to predict the interplay of such complex mechanisms. A grower's own observations are the best check on any
projection garden makes, which is why it asks for them ([Measuring soil temperature](../ag_science/soil_temp.md)), and why each
season's records can make the next season's projections better.

### The stand-ins, listed

Each simplification the model makes today, and where it is explained. Each is labeled an estimate or assumption where
it appears (rule 8: orange italic in the workbook and report), and the grower can edit it.

| Stand-in | What it simplifies | Explained in |
|---|---|---|
| Planting templates' offsets | set for one garden at about 33.5° N (zone 8b); fixed days, not scaled by a variety's own days to maturity | [When to plant](../ag_science/planting_windows.md), [garden location](garden_location.md) |
| The winter slow-down window (Nov 22 to Feb 1) and `winter_growth_factor` (30 %) | day length, light and cold together, as two fixed dates and one pace, the same for every crop | [Growing through winter](../ag_science/winter.md#6-how-garden-models-it-today) |
| Germination multipliers by month | soil temperature, as a monthly multiplier rather than a reading | [Growing through winter](../ag_science/winter.md#6-how-garden-models-it-today) |
| Frost dates | the nearest NOAA station's normals, at the chosen probability; the station may be miles away, or higher or lower | [When to plant](../ag_science/planting_windows.md#2-frost-dates-are-probabilities), [garden location](garden_location.md) |
| Generic crop profiles | a variety's blanks filled from its crop in general, marked **estimated** until researched | `garden crops list --unresearched FIELD` (Usage) |
| Yields per plant, harvest windows | estimates until a grower's own harvests replace them | the garden log (#154) |
| Budget figures (`seed_overage_factor` 2.5, soil top-up 25 %, soil and bag prices) | placeholders and assumptions, labeled as such on Settings | Settings |
| No season-length check | a window is offered even where the frost-free season may be too short for it | [When to plant](../ag_science/planting_windows.md#5-what-it-doesnt-do-yet) |

## How the code is kept

7. **Every change is a reproducible script, applied in place.** No hand-edited outputs.
8. **Never regress earlier work.** Charts, titles, layout, columns and the Weekly and Budget numbers stay as they
   were; a change is checked against them before and after.
9. **Open source and light.** Python, with open-source dependencies only (pypdf, matplotlib, Playwright for the
   report). No office suite: the workbook is an optional view any spreadsheet program can open. Playwright and git
   are optional at run time: without one, garden says what's missing and falls back.
10. **Polite on the web.** It says who it is, respects robots.txt, never disguises a scraper as a browser and never
    evades bot protection. Saved pages (`--html`) are always an option.
11. **Accessible.** Color is never the only cue, and the default colors are a color-blind-safe palette
    ([colors](../app/colors.md)).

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
`tests/acceptance/NNNN_<topic>.t`. A decision only the maintainer can make goes in the ticket's **Questions on Design**.
Every pull request comes with a command-by-command test recipe. Details: [docs/CONTRIBUTING.md](../CONTRIBUTING.md).
