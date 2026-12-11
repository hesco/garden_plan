# garden's documentation

`garden docs` (or `garden docs index`) opens this page. `garden docs app`, `garden docs ag_science`, `garden docs dev`
and `garden docs claude` open one part of it; `garden docs --list` prints every page as plain text (#193).

## Using garden

For gardeners: how to install garden, plan a garden with it, and read what it makes. [README.md](../README.md) is the
short version of this list.

- [Install garden](install.md)
- [Try garden out for the first time](getting_started.md), including [the example site](getting_started.md#the-example-site)
- [Command line usage](../Usage.md), with a page for each command (`garden plant`, `garden report`, …) and
  [the options every command takes](Usage.options.md)
- [Choosing your own colors](colors.md)
- [Offering feedback](feedback.md), and trying a fix before it's merged
- [Contributing financially](funding.md)

## Growing science

What garden's projections rest on: the research, what it says, and what we don't know.

- [Growing through winter](winter.md): day length, light, temperature and soil, and how garden models them
- [Measuring soil temperature](soil_temp.md): what to record, and why it matters

## Developing garden

For contributors and reviewers: how garden is built, and why.

- [Contributing to development and testing](../CONTRIBUTING.md)
- [Development principles](principles.md), including [what we know, and what we don't](principles.md#what-we-know-and-what-we-dont)
- [Architecture and file layout](architecture.md)
- Design notes: [growing spaces](growing_spaces.md), [growing units](growing_units.md),
  [writing the workbook without LibreOffice](odfpy_workbook.md), [packaging](../Package.md)
- [Development history](development_history.md), and the [design records](issues/) it refers to

## Claude

The notes Claude works from on this project: [CLAUDE.md](../CLAUDE.md) and [the handoff notes](../HANDOFF.md). (#175
moves them into `.claude/`, with `.claude/index.md` as their index.)
