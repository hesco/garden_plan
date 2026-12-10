# Try garden out for the first time

[Back to the README](../README.md) · First: [install garden](install.md) (about 15 minutes, with the postal-code tables)

**Status: alpha.** The planting templates and crop estimates are tuned for zone 8b (Fairburn, GA) and not yet checked
elsewhere. If something is wrong for your area, please [tell us](feedback.md).

**1. Make your garden:**

```
garden init --postal 12345      # your ZIP code; answer the questions (Enter keeps the default)
cd ~/Documents/garden_plan      # where it was made (`garden config paths` shows it)
garden doctor                   # 0 failure(s)
```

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
- Planting into fall or winter? [Growing through winter](winter.md) explains why plants slow down, and how garden stretches their dates.
- Every command has `--help`; [Usage.md](../Usage.md) describes them all.
- Status lines are colored on a terminal (ok, WARN, FAIL) in a color-blind-safe palette; to disable or choose your own, see [docs/colors.md](colors.md).