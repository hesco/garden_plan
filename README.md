# garden_plan

**garden** helps you plan a container garden of grow bags that feeds you: what to grow, when to start seed and
transplant, how many grow bags to commit, how much soil and seed to buy, what it costs, and how many pounds of food it
should give you, week by week. You plan in a spreadsheet; the `garden` command keeps the plan, does the calculations,
and builds a PDF report to keep. Why it exists, and why now: [the maintainer's own words](docs/app/why_garden_now.md).

It's a planning tool: it helps, it never blocks. Try an idea months ahead with details still undecided, and the plan
gets more precise as you fill in the blanks. Your data is plain text you own, and every estimate is labeled as one.

**Status: alpha.** The planting templates and crop estimates were made for zone 8b and are not yet checked
elsewhere: telling us what's wrong for your area is exactly the feedback wanted.
This tool is most useful for container gardeners, though we are planning changes to better accommodate those who
grow in garden beds or in rows and other growing spaces (#7).

## Entering data

garden is meant to become a hosted service, perhaps with apps for phones and desktops. Today it is a maturing
command-line tool, `garden`, whose subcommands do a growing list of useful jobs. As you plan how to feed your family,
you may find its spreadsheet workflow the least tedious:

```
garden plant enable VARIETY     # add plantings of a variety to your plan
garden sheet build              # your garden's data, as a spreadsheet
garden sheet pull               # your changes, back into the database
garden report build             # a PDF report of the garden you intend
```

In between, edit the Settings, and on Plantings above all `bags_to_plant`: how many grow bags each planting gets, for
seed or for crowns, tubers, cuttings and the like. `sheet pull` also brings back your Varieties and Market Prices, and
each planting's status, dates and notes. The report offers a wide range of insight to inform your planning.

## Contents: each page, in this folder or on GitHub

| Topic | In this folder | On GitHub |
|---|---|---|
| Why this application? Why now? | [docs/app/why_garden_now.md](docs/app/why_garden_now.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/why_garden_now.md) |
| Install garden | [docs/app/install.md](docs/app/install.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/install.md) |
| When another program is also called garden | [docs/app/different_garden_installed.md](docs/app/different_garden_installed.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/different_garden_installed.md) |
| Development principles | [docs/dev/principles.md](docs/dev/principles.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/dev/principles.md) |
| Try garden out for the first time | [docs/app/getting_started.md](docs/app/getting_started.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/getting_started.md) |
| Snapshots, not files: how garden remembers your plan | [docs/app/snapshots.md](docs/app/snapshots.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/snapshots.md) |
| Command line usage | [docs/app/Usage.md](docs/app/Usage.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/Usage.md) |
| Architecture and file layout | [docs/dev/architecture.md](docs/dev/architecture.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/dev/architecture.md) |
| Growing through winter: why plants slow down, and how garden models it | [docs/ag_science/winter.md](docs/ag_science/winter.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/ag_science/winter.md) |
| Glossary: the words garden uses, in plain words | [docs/ag_science/glossary.md](docs/ag_science/glossary.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/ag_science/glossary.md) |
| Contributing to development and testing | [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/CONTRIBUTING.md) |
| Offering feedback | [docs/app/feedback.md](docs/app/feedback.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/feedback.md) |
| Privacy: what garden sends, when, and to whom | [docs/app/privacy.md](docs/app/privacy.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/privacy.md) |
| Contributing financially | [docs/app/funding.md](docs/app/funding.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/app/funding.md) |
| The whole library, by audience (`garden docs` opens it) | [docs/INDEX.md](docs/INDEX.md) | [read on GitHub](https://github.com/hesco/garden_plan/blob/master/docs/INDEX.md) |
