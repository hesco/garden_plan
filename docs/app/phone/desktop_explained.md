# garden-plan, the desktop app, explained

garden-plan is the desktop half of garden: free and open source, for Linux and Windows. This phone app is its
notebook in the garden.

## What the desktop keeps

- **Your plan**: what you'll grow, in how many bags or beds, and when. Every planting starts with 0 bags, so trying
  an idea costs nothing until you turn it on.
- **Your dates**: from your site's frost dates it works out when to start seeds indoors, sow, plant out and harvest
  each planting. See [When to plant](../../ag_science/planting_windows.md).
- **What it's worth**: how much each planting should yield, and what it costs against what the food is worth at the
  market.
- **Your seeds**: vendors, prices, and the lots you've bought or saved.
- **Your log**: everything that happened in the garden, from the phone and from the desktop.

## What it makes

- A report of the season, as a PDF: the charts, the plantings, the harvest weeks, the budget.
- A calendar of the plan's planting actions, to import into your phone's calendar
  ([`garden cal`](../Usage.garden.cal.md)).
- A shopping list of the seeds and supplies the plan needs.

## How the phone and the desktop work together

1. On the phone, record what happens: a sowing, a plant-out, a harvest, a frost, a note.
2. Carry the log to the desktop. Until syncing is built (#390), the menu's **Sync desktop with phone** page exports
   it to a file; on the desktop, `garden log import FILE` reads it
   ([keeping a garden log](../Usage.garden.log.md)).
3. On the desktop, harvests, sowings and plant-outs move your plan along: a planting sown late shifts its harvest.
4. Soon the plan comes back to the phone too, so the phone knows what's due this week (#387).

## Getting it

Download garden-plan at <https://garden.yourmessagedelivered.com/download>, or see
[Install garden](../install.md).
