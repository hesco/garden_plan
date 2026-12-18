# Sample gardens

The mixes behind `garden gardens sample` (#277), one CSV per sample, grouped by the question a sample answers.

| Folder | Answers | Samples |
|---|---|---|
| `feed_me/` | When will this feed me? | `spring`, `summer`, `fall`, `winter` (harvests in that season, however long before it the planting goes in), `four-season`, `perennial-only` |

Each row is one window of `data/templates/planting_templates.csv` (crop, anchor, start method), with a few words on why
it's there. A sample uses each crop's window that harvests most in its season (@hesco, #278 Q3, 2026-12-16): to be fed
in winter, kale's fall planting, not its winter sowing. `tests/unit/test_samples.py` checks both.

More groups are planned (#283): what can I plant now (by month), by hardiness zone, and from published growers' guides.
