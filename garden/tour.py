"""The guided tour of the desktop window (#459): a few short steps, each pointing at something on a real page, that
show a first-time gardener what garden-plan is for and how useful it can be. The words are all here, in one place,
for translation later (#297). Drafted by Claude for @hesco to edit (#459 Q2)."""

# Each step: the page it's on, the element it points at (an id on that page; none for the welcome), a title and a
# sentence or two. A step whose element isn't on the page (a plan with nothing in it yet) shows without pointing.
STEPS = [
    {"page": "/", "target": None, "title": "Welcome to garden-plan",
     "text": "garden-plan helps you plan a garden that feeds you all year: what to plant, when, and how much it may "
             "give. Here it is in six short steps; skip any time."},
    {"page": "/", "target": "find", "title": "Find a crop",
     "text": "Type a few letters of any crop's name. Add puts it in your plan; a planting already there gets its "
             "bags right here."},
    {"page": "/", "target": "variety", "title": "Add it to your plan",
     "text": "Choose a crop and one of its planting windows: garden works out every date, from starting seeds "
             "indoors to the last harvest, from your frost dates."},
    {"page": "/", "target": "plan-table", "title": "Your plan",
     "text": "Each row is a step (start indoors, transplant, sow) with its dates. Record what you've done as you go, "
             "and the plan keeps up."},
    {"page": "/weeks", "target": "weeks-chart", "title": "What it feeds, week by week",
     "text": "A bar for each week's harvest. Red marks the weeks with nothing to eat; below the chart, the plantings "
             "that would fill them. Every pound is an estimate, and says so."},
    {"page": "/shop", "target": "page-title", "title": "What to buy",
     "text": "The bags, soil and seed your plan needs, with what you already own counted."},
    {"page": "/report", "target": "report-actions", "title": "Take it to the garden",
     "text": "The whole plan on paper: make the PDF, or read it here and print it. Below, the plan's tasks "
             "as a calendar, for your phone or computer."},
    {"page": "/gardens", "target": "page-title", "title": "Your gardens",
     "text": "Try another sample, make your own, or switch gardens. Take this tour again any time: Take the "
             "tour, in the menu."},
]

# The tour's buttons and its line of progress.
LABELS = {"next": "Next", "back": "Back", "skip": "Skip the tour", "done": "Done", "step": "Step {n} of {total}"}
