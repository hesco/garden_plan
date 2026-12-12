# Reports from the garden log (#206). Design note

Status: **proposal, for the maintainer's decision.** No code yet. The log itself (#154) isn't built. Its entry types
and its schema are decided (2026-12-11); harvest units and append-only entries are still open. This note assumes
the answers #154 suggests for those.

The maintainer, 2026-12-11: "As a user / gardener who has used `garden log` to maintain a journal of gardening
activities, I want `garden report` to be extended with new sub-commands to query the available log entries in
various and useful ways."

## What the log will hold (from #154)

One row in a narrow `journal` table per thing done or measured, made at a keyboard or on a phone in the field
(the maintainer, 2026-12-11):

| field | example | notes |
|---|---|---|
| `id` | a UUID | made where the entry is made, so phone entries merge (#154 Q6) |
| `when` | 2027-06-14 07:40 | date, and time where it matters (soil temperature) |
| `entry_type` | `harvest` | one of #154 Q1's entry types |
| `planting`, `variety`, `space` | `kale…\|NOW26\|0\|transplant` | whichever apply; a harvest may name only the variety |
| `quantity`, `unit` | 1.2 lb | stored in a base unit (grams), the unit entered kept |
| `note` | "first frost nipped the tips" | free text; `--next-season` marks an insight |
| `source` | `cli`, `phone`, `serve` | where it was entered |

Data that only some entry types need goes in related tables, linked by foreign key: a purchase's vendor, item and
price; a soil test's readings; a germination's seeds sown and seedlings up; a use's destination (eaten, preserved,
given, sold, lost). Some types need the journal row alone, some one related table, some two or more; the model knows
which, and the command prompts for them.

## Two layers: the entries, and the questions

- **`garden log list`** (#154) shows the entries themselves, filtered. It's the journal.
- **`garden report QUESTION`** (this note) adds them up and answers a question, with the plan's projection beside
  the actual wherever the plan has one. It's the analysis.

`garden report build` keeps its meaning: the PDF. The new subcommands print to the terminal, and each one is also a
section the PDF can carry.

## Principles for every report

1. **One question per subcommand, named for it.** `garden report harvest` answers "what did I harvest?". A grower
   shouldn't have to compose a query.
2. **Planned against actual, side by side.** The plan already projects harvests by week, a budget, and dates for
   every planting. A report puts the log's actuals next to those, with the difference. That comparison is what makes
   next season's plan better.
3. **A sparse log still gets an answer (rule 9).** Each report opens with how much of the season it rests on: "harvests
   logged for 5 of 12 plantings; the other 7 are left out of the totals." It never refuses for lack of entries.
4. **Estimates stay labeled (rule 8).** A projection is an estimate; a logged harvest isn't. Where a report computes
   something from estimates (value at market prices, say), it says so, and the PDF shows it orange italic.
5. **The same filters everywhere:** `--season 2027` (or `--year`), `--since`/`--until`, `--variety`, `--crop` (the
   species), `--planting`, `--space`, `--type` (the entry type). And one grouping option where a report groups: `--by week|month|
   variety|crop|planting|space`.
6. **The same outputs everywhere:** a table on the terminal (the default), `--csv` for a spreadsheet, `--json` for
   scripts and for the API.
7. **For the GUI and the phone (#25, #101):** each report is an importable function, `garden.reports.harvest(garden,
   filters) -> rows`, with a JSON route (`GET /api/v1/reports/harvest?season=2027`). The command only prints what the
   function returns.

## Recommended subcommands

In the order Claude would build them. The first four answer the questions a season is judged by; the rest refine one
part of the plan each.

### First: what a season is judged by

**1. `garden report harvest`: what did I harvest, against what the plan projected?**
- Pounds by week (the default), or `--by variety|crop|planting|month`; totals for the season.
- Beside each: the plan's projection for the same weeks, the difference, and the share of the projection reached.
- Yield per bag (or per square foot, once #7's units exist), against the variety's `est_yield_lb_per_plant`.
- First and last harvest dates against the planting's harvest window.
- Needs: `harvest`. Without harvests it shows the projection alone, saying so.

```
$ garden report harvest --season 2027 --by crop
Harvests logged for 9 of 14 enabled plantings (5 have none yet: left out of the totals).

crop        logged lb   projected lb   difference   share   per bag
kale             18.4           14.0         +4.4    131%      2.3
lettuce           6.1           11.5         -5.4     53%      0.8
tomato           41.0           48.0         -7.0     85%      8.2
...
season           88.3          104.5        -16.2     84%
```

**2. `garden report season`: how did the season go, on one page?**
- Food: pounds harvested against the plan's projection, and pounds that fed the household (from `use`, if logged).
- Money: spent against the plan's budget; cost per pound harvested; the harvest's value at market prices (the plan's
  `market_prices`, so an estimate, labeled), and so what the garden saved.
- Gaps: the weeks with no harvest, against the plan's projected hungry gaps (#119).
- Next season: the insights marked `--next-season`, by crop.
- It's the summary page at the front of the PDF's log section, and the page `rollover` (#87) shows before next year's
  plan is made.

**3. `garden report spending`: what did I spend, against the budget?**
- By category (seed, plants, soil, bags, amendments, tools, water), by vendor, by month; against the plan's budget and
  `garden shop`'s list: bought, not bought, bought and not on the list.
- Cost per pound harvested, overall and by crop, where purchases name the crop.
- Needs: `purchase`.

**4. `garden report timeline`: when did things actually happen?**
- For one planting (`--planting`) or every planting of a variety: each step planned against done (seed-start,
  germinate, plant-out, first harvest, last harvest; or fail, with why), and the days between.
- The days that matter for next year: sowing to germination, and sowing (or planting out) to first harvest, against
  the variety's `days_to_germinate` and `days_to_harvest`.
- Needs: the planting actions. `plant status` changes count too.

### Then: one part of the plan each

**5. `garden report germination`: how did my seed come up?** Per seed lot (vendor, variety, the year it was packed),
seeds sown against seedlings up, and days to germinate against the variety's; with the soil temperature at sowing
where one was logged within a few days. It tells you which packets to buy again. Needs: `seed-start` or `direct-sow`
with a count, and `germinate`.

**6. `garden report care`: what did I do for each space and planting?** Watering and feeding over time, per space or
planting, with the gaps between them ("east bed: 9 days without water, 2027-07-02 to 07-11, during 92 °F highs" when
air temperature was logged), and feeding against a schedule (#100). Needs: `water`, `feed`, `amend`.

**7. `garden report soil-temp`: how warm was my soil, against what the model assumes?** Readings by space and depth,
week by week, beside the winter slow-down's dates and the cold-soil thresholds (#181). The PDF's chart is #190's.
Needs: `soil-temp`.

**8. `garden report pests`: what troubled which crops, and what worked?** By crop and month: what was seen, what was
done, and whether a later entry says it helped. Needs: `pest`.

**9. `garden report use`: what became of the harvest?** Eaten fresh, preserved, given away, sold, lost; the share that
fed the household. Needs: `use`. This is the measure the project exists for, so it may belong in the first group once
`use` is in the log (Q1).

**10. `garden report notes`: what did I tell myself for next season?** The `--next-season` insights, by crop, and
every note filtered as asked. `rollover` (#87) shows the same list.

### Later

- **Seasons compared:** `--compare 2026` on any report puts last season's column beside this one's.
- **Calibration, proposed:** `garden report calibrate` lists changes the log supports to the varieties' values (days
  to germinate and to harvest, yield per plant, germination rate), each with the entries it rests on. Accepting one
  changes the variety with provenance "your log, 2027". Never silently (rules 4 and 8).
- **Growers compared:** once growers can share anonymized harvests (#149), "your kale yield against N other growers in
  zone 6b". Opt-in, and later.

## Which log actions each report needs

| report | needs | with only some of it |
|---|---|---|
| harvest | `harvest` | the projection alone, saying so |
| season | `harvest`, `purchase` | each part says what it lacks |
| spending | `purchase` | the budget alone |
| timeline | the planting actions | planned dates, with "not logged" for the rest |
| germination | sowing with a count, `germinate` | days to germinate without a rate |
| care | `water`, `feed`, `amend` | the entries, without the gaps' context |
| soil-temp | `soil-temp` | the model's assumptions alone |
| pests | `pest` | |
| use | `use` | harvests, with "not recorded" for what became of them |
| notes | `note` | |

#154 Q1's answer (every entry type suggested) makes all of them possible. `harvest`, `purchase` and the planting actions are the ones
the first four reports need.

## In the PDF

`garden report build` gains a section when the log has entries for the plan's season: the season summary (2) first,
then harvest (1), spending (3) and whichever others have data, each a page or two of the same tables, with a chart
where a chart says it better (harvest by week, planned against actual; soil temperature by week). With no entries,
the report is as it is today.

## Questions for the maintainer

These go to #206's Questions on Design.

1. **Which to build first.** Claude suggests 1 to 4 (harvest, season, spending, timeline), then the rest as the log's
   actions arrive. Is `use` (9) first-group, since feeding the household is the point?
2. **Names.** Question-named subcommands of `garden report` (`garden report harvest`), as here; or nouns under a
   new target (`garden harvests`, `garden spending`); or under the log (`garden log report harvest`)?
3. **The PDF.** A log section whenever the log has entries for the season, or only with `report build --with-log`?
4. **Calibration.** Is `garden report calibrate` (proposals to change the varieties' values from your own log) in
   scope, and when?
5. **Value at market prices.** The plan keeps wholesale, retail and farmers market prices. Which one says what the
   harvest saved you: retail (what you'd otherwise pay), or a setting?
6. **Units.** Pounds by default (the plan's unit), with a setting for kilograms?
