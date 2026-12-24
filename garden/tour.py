"""The guided tour of the desktop window (#459): a few short steps, each pointing at something on a real page, that
show a first-time gardener what garden-plan is for and how useful it can be. The words are all here, in one place,
for translation later (#297). Claude's draft, edited by @hesco (in chat, 2026-12-21 14:35; #459 Q2); his first step split in two, the
welcome and the sample plan (in chat, 2026-12-21 15:02)."""

# Each step: the page it's on, the element it points at (an id on that page; none for the welcome), a title and a
# sentence or two. A step whose element isn't on the page (a plan with nothing in it yet) shows without pointing.
STEPS = [
    {"page": "/", "target": None, "title": "Welcome to garden-plan",
     "text": "garden-plan helps you plan a garden that feeds you all year: advising you on what to plant, when, and "
             "how much it might give back. Here is our ten minute quick tour of your new garden planning application "
             "in ten short steps; skip any time."},
    {"page": "/", "target": "garden-name", "title": "A sample plan, to explore safely",
     "text": "You are looking at a sample plan. We have other samples you might consider. The samples are here so "
             "you can safely explore this tool. After the tour you can create a plan for your own garden; choose "
             "your favorite varieties and get started for real."},
    {"page": "/", "target": "find", "title": "Find a crop",
     "text": "Type a few letters of any crop's name. Choose the planting windows from among those available. Choose "
             "how much garden space you are allocating. The Add button puts it in your plan; a planting already in "
             "the plan allows for you to change the number of grow bags allocated. Many quickly maturing cut-once "
             "crops are suitable for succession plantings. Try it out, see it add three or four plantings to your "
             "plan, spaced two weeks apart, perhaps."},
    {"page": "/", "target": "variety", "title": "Add it to your plan",
     "text": "Choose a crop and one of its planting windows: garden works out every date, from starting seeds "
             "indoors to the last harvest, from your frost dates."},
    {"page": "/", "target": "plan-table", "title": "Your plan",
     "text": "Each row is a step (start indoors, transplant, sow) with its dates. Use the journal function to log "
             "what you've done as you go, and the plan keeps up, adjusting the plan to reality."},
    {"page": "/weeks", "target": "weeks-chart", "title": "What it feeds, week by week",
     "text": "A bar for each week's harvest. Red marks the weeks with nothing or too little to eat; below the chart, "
             "are listed the plantings that would fill them. Every pound is an estimate, and says so."},
    {"page": "/shop", "target": "page-title", "title": "What to buy",
     "text": "The bags, soil and seed your plan needs, accounting for what you already own."},
    {"page": "/report", "target": "report-actions", "title": "Take it to the garden",
     "text": "The whole plan on paper: make the PDF, or read it here and print it. Below, the plan's tasks "
             "as a calendar, for your phone or computer. garden-plan offers reports useful to planning, shopping "
             "and execution."},
    {"page": "/journal", "target": "journal-form", "title": "Your garden journal",
     "text": "It will keep your garden journal. Try adding a few entries on the sample garden. Record your last "
             "seed order, the starts you set out last weekend, the aphids you found on this morning's inspection, "
             "the baking powder/oil/dish soap solution applied to kill them off."},
    {"page": "/glossary", "target": "glossary", "title": "The words we use",
     "text": "New to gardening? Use our glossary to understand the terminology used in this application."},
    {"page": "/feedback", "target": "feedback-options", "title": "Tell us",
     "text": "Does this application work for you? Let us know. Have a great idea for improving this tool? Ask for a "
             "new feature. Found a bug? They don't report themselves. Want to say thanks? We have ways for you to "
             "do that as well."},
    {"page": "/gardens", "target": "page-title", "title": "Your gardens",
     "text": "Try another sample, make your own, or switch gardens. Take this tour again any time: Take the "
             "tour, in the menu."},
]

# The tour's buttons and its line of progress.
LABELS = {"next": "Next", "back": "Back", "skip": "Skip the tour", "done": "Done", "step": "Step {n} of {total}",
          "opening": "Opening the page…", "closing": "Closing the tour…"}
