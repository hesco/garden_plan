# Try garden out for the first time

[Back to the README](../../README.md) · First: [install garden](install.md) (about 15 minutes, with the postal-code tables) · Why: [why this application, and why now](why_garden_now.md)

New to gardening? The [glossary](../ag_science/glossary.md) explains the words garden uses: succession, direct sow,
planting window, hungry weeks, and the rest.

**Status: alpha.** The planting templates and crop estimates were made for zone 8b and are not yet checked
elsewhere. A garden made without a postal code plans for [the example site](#the-example-site), Lawrence, KS. If something is wrong for your area, please [tell us](feedback.md).

**Does `garden` run this program?** Other programs are called `garden` too. If `garden doctor` below doesn't answer
as garden does, or `garden init` opens a game or talks about Kubernetes, see
[when another program is also called garden](different_garden_installed.md); meanwhile every command here works as
`garden-plan` (`garden-plan init backyard`).

**0. See a sample garden first** (#277). One command makes a garden from a mix the project picked, one bag of each
crop, and lists when each goes in and when it harvests:

```
garden gardens sample fall                    # a mix that harvests between the fall equinox and the winter solstice
garden gardens sample fall --report --replace # the same, and its report right away (the charts: page 3)
```

The samples are `spring`, `summer`, `fall`, `winter`, `four-season` and `perennial-only`; with none named, garden
asks. Each is for the season coming up, and names the crops it's already too late to plant for it; add a year for
another (`garden gardens sample winter 2028`). `garden gardens sample perennial-only started 3` shows a perennial bed planted three years ago, bearing now. A
sample plans for your garden's site once you have one (step 1), and for [the example site](#the-example-site) until
then. Each sample is a garden of its own in your list (`garden gardens list`); it never becomes your default.

**1. Make your garden:**

```
garden init backyard --postal 12345     # name it; your ZIP code; answer the questions (Enter keeps the default)
cd ~/Documents/garden_plans/backyard    # where it was made (`garden config paths workspace` shows it)
garden doctor                           # 0 failure(s)
```

Each garden gets its own folder under `~/Documents/garden_plans/`: `garden init "Mom's yard"` makes
`garden_plans/moms_yard`, keeping the name as you wrote it in its `garden.toml`. Folder names use only lowercase
letters, digits, `_` and `-`, so they're safe in commands and web addresses. To put a garden somewhere else, give a
folder instead of a name (`garden init ~/elsewhere/plot`).

It prints the plan year and its anchor dates: `NOW26` (today), `LSF27` (last spring frost 2027), `FFF27` (first fall
frost) ... Every planting date is counted from one of these.

**2. Choose what to grow:**

```
garden plant templates                                   # crops with planting templates, and their windows
garden plant templates "Kale (variety TBD)"              # one crop's windows: start indoors, transplant, sow ...
garden plant enable "Kale (variety TBD)" --window LSF27 --bags 2 --yes
garden plant list --enabled --dates                      # what you added, with sowing and harvest dates
```

**3. The report, and the workbook (optional):**

```
garden sheet build              # data/local/out/garden_plan_2027.ods (about 10 s)
garden sheet open               # opens it in your spreadsheet program: plan there, adjust bags, save
garden sheet pull               # reads your edits back
garden report build             # data/local/out/report/garden_plan_2027_report.pdf (1-3 minutes)
```

**4. Keep it:** `garden save` writes your plan as text and, with `--init-local` the first time, keeps its history in a
git repository of its own (git needs your name and email: `git config --global user.name ...` and `user.email`).

**Good to know:**
- Changing a frost date moves the plan: `garden config set site.last_spring_frost 04-01` lists the plantings that move
  and asks first. `garden config zone` does the same from your postal code.
- Add a variety from a seed vendor's page: `garden seed add URL` ([`garden seed`](Usage.garden.seed.md)).
- Planting into fall or winter? [Growing through winter](../ag_science/winter.md) explains why plants slow down, and how garden stretches their dates.
- Every command has `--help`; [docs/app/Usage.md](Usage.md) describes them all.
- Status lines are colored on a terminal (ok, WARN, FAIL) in a color-blind-safe palette; to disable or choose your own, see [docs/app/colors.md](colors.md).

## The example site

A garden made without a postal code (or outside the US, until garden covers it) uses the example site's values, and
the report's cover says so. The example site is Lawrence, Kansas, postal code 66044, near the middle of the country:

| | value | source |
|---|---|---|
| hardiness zone | 6b | the 2023 USDA Plant Hardiness Zone Map[^zone] |
| latitude | 39.0 degrees North | the 66044 postal area's center |
| last spring frost | Apr 17 | NOAA 1991-2020 normals, Lawrence station, 30 % probability[^frost] |
| first fall frost | Oct 22 | the same |

Giving your own postal code (`garden init --postal`, or `garden config zone --postal` later) replaces them with your
own, from the same public sources (`garden site lookup`); typed values win over both.

[^zone]: USDA Agricultural Research Service, *2023 USDA Plant Hardiness Zone Map*, https://planthardiness.ars.usda.gov/.
[^frost]: NOAA National Centers for Environmental Information, *U.S. Climate Normals 1991-2020*,
    https://www.ncei.noaa.gov/products/land-based-station/us-climate-normals; the Lawrence station's 30 % dates as
    tabulated by the Old Farmer's Almanac, https://www.almanac.com/gardening/frostdates/KS/Lawrence (accessed
    2026-12-10).
