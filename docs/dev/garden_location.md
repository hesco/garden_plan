# Design note: garden location (#41)

What depends on where you garden: which values follow your site, which don't yet, and where each comes from. Why
planting dates count from frost dates rather than zones, and the science behind it: [When to plant](../ag_science/planting_windows.md).

garden's estimates were first made for one garden of grow bags in metro Atlanta (USDA zone 8b, latitude 33.5); the
example site is now Lawrence, KS (66044, #169). `garden init` and `garden config zone` look up a US postal code's
zone, latitude and frost dates (#8), but not every value follows them yet. This page lists the values that depend on your site, where each one lives, and which
commands use it, so you know what to check by hand.

| Value | Depends on | Where it lives | Set by | Used by |
|---|---|---|---|---|
| Frost and anchor dates (NOW, LSF, FFF) | your frost dates | Settings rows 6-9; `garden.toml` `[site]` last_spring_frost, first_fall_frost | `init`, `config zone`, `config set` (moves the plantings: `reanchor`, #40) | every planting date (`garden.model`), `plant enable` windows, the report |
| Frost-date probability | how much risk you take | `garden.toml` `site.frost_probability` | `init`, `config set` | the frost dates above, when looked up |
| Zone | winter low temperature | `garden.toml` `site.zone` | `init`, `config zone` | **recorded only**: titles and texts (#32). It moves no date and filters no crop yet |
| Latitude | day length | `garden.toml` `site.latitude` | `init`, `config zone` | `init` adds a "check these" note to the winter-stall settings when you are more than 2 degrees from 33.5. It moves no date (`reanchor` says so) |
| Winter stall window and growth factor | latitude (day length below about 10 h) | Settings rows 30-34 (`winter1_stall_start` ...) | the template (Atlanta estimate); edit on Settings | `garden.model` winter growth delay, and so every in-bag and harvest date in winter |
| Germination time by month | soil temperature | Settings month table (`germ_time_multiplier`) | the template (Atlanta estimate); edit on Settings | `garden.model` cold-soil germination days |
| Cold hardiness, bolt and heat thresholds | the crop, compared with your temperatures | Varieties `cold_hardy_to_F`, `bolt_risk_temp_F`, `heat_tolerance_F` | seed pages, `crops set`, the workbook | shown in the report's variety pages. Nothing compares them with your climate yet |
| Whether perennials overwinter in a bag | zone, and bag insulation | not modeled: perennials stay in their bag to the plan horizon | n/a | Budget bag counts, `plant templates` (`perennials = no` hides them, #47) |
| Planting windows and offsets | season length | `data/templates/planting_templates.csv` (zone 8b) | the template | `plant templates`, `plant enable` |
| Market prices | your market | Market Prices table (Atlanta terminal market, USDA retail, regional farmers-market proxy); `garden.toml` `market.region` | research; `market.region` is recorded only | Budget and report harvest values |
| Generic crop profiles | nothing site-specific in principle, but written for zone 8b grow bags | `data/crops/crop_reference.json` (provenance below) | `crops set CROP FIELD VALUE --source` | seed ingest fills a new variety's blanks from it; `plant enable` borrows templates through its aliases |

## Provenance of the generic crop profiles

Every value in `crop_reference.json` is `provenance_default` (estimated: general horticultural knowledge for zone 8b
grow bags, not looked up per crop) unless the crop's own `"provenance"` table names a source:

```json
"turnip": {
  "values": {"days_to_harvest": 40, ...},
  "provenance": {"days_to_harvest": {"provenance": "user", "source": "UGA Extension C 963"}}
}
```

`garden crops set turnip days_to_harvest 40 --source "UGA Extension C 963"` writes that. A variety that later
inherits the value (seed ingest filling blanks) still records it as **estimated** for itself, because the value is
for the crop in general, not this variety (rule 8: estimates are shown orange italic). Its source then names the
reference's source.

## Do the planting templates need zone profiles?

Not yet. The templates are offsets from the frost anchors, so they already move with your frost dates. Two cases do
not follow:

- **Long or short seasons.** Zone 6 has a short gap between frosts. A fall window offset from FFF can land before a
  spring window's harvest ends, and zone 10 may have no winter stall at all.
- **Hot summers.** Zones 9-10 need a mid-summer gap for cool-season crops that zone 8b does not.

When the alpha testers outside zone 8b report what is wrong (they are the first source of corrections), the proposal is
per-zone overrides in `data/crops/template_zones.csv` (crop, window, zone range, offset change or "skip"), applied by
`plant enable`. That keeps one template and records only the differences. `data/zones/` is not the place: it holds the
generated postal-code tables.
