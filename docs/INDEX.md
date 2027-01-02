# garden's documentation

`garden docs` (or `garden docs index`) opens this page. Each part has its own folder and index (#184): `garden docs app`,
`garden docs ag_science`, `garden docs dev` and `garden docs claude` open them. `garden docs --list` prints every page
as plain text (#193).

## Using garden

This part's own index: [docs/app/](app/README.md).

For gardeners: how to install garden, plan a garden with it, and read what it makes. [README.md](../README.md) is the
short version of this list.

- [Why this application? Why now?](app/why_garden_now.md): the maintainer's own words
- [Install garden](app/install.md), and [when another program is also called garden](app/different_garden_installed.md)
  - on [Windows](app/install_windows.md), a [Mac with VirtualBox](app/install_macos.md), [Debian, Ubuntu and Mint (.deb)](app/install_debian.md), [Fedora and others (.rpm)](app/install_rpm.md), or [with git](app/install_git.md)
- [Try garden out for the first time](app/getting_started.md), including [the example site](app/getting_started.md#the-example-site)
- [Snapshots, not files](app/snapshots.md): how garden remembers your plan, and how to go back
- [Command line usage](app/Usage.md), with a page for each command (`garden plant`, `garden report`, …) and
  [the options every command takes](app/Usage.options.md)
- [Choosing your own colors](app/colors.md)
- [Offering feedback](app/feedback.md), and trying a fix before it's merged
- [Privacy](app/privacy.md): what garden sends, when, and to whom
- [Contributing financially](app/funding.md)

## Growing science

This part's own index: [docs/ag_science/](ag_science/README.md).

What garden's projections rest on: the research, what it says, and what we don't know.

- [Growing through winter](ag_science/winter.md): day length, light, temperature and soil, and how garden models them
- [Measuring soil temperature](ag_science/soil_temp.md): what to record, and why it matters
- [When to plant](ag_science/planting_windows.md): dates counted from your frost dates, not zone profiles (#41)
- [Glossary](ag_science/glossary.md): the words garden uses, in plain words

## Developing garden

This part's own index: [docs/dev/](dev/README.md).

For contributors and reviewers: how garden is built, and why.

- [Contributing to development and testing](CONTRIBUTING.md)
- [Development principles](dev/principles.md), including [what we know, and what we don't](dev/principles.md#what-we-know-and-what-we-dont)
- [Architecture and file layout](dev/architecture.md)
- Design notes: [garden location](dev/garden_location.md) (what depends on where you garden), [growing spaces](dev/growing_spaces.md), [growing units](dev/growing_units.md),
  [writing the workbook without LibreOffice](dev/odfpy_workbook.md), [packaging](dev/Package.md)
- [Development history](dev/development_history.md), and the [design records](dev/issues/) it refers to

## Claude

The notes Claude works from on this project, in `.claude/`:

- [Their index](../.claude/index.md)
- [The project guide](../.claude/CLAUDE.md)
- [The handoff notes](../.claude/HANDOFF.md)
