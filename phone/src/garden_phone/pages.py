"""The phone's three-dot menu (#388): its entries in order, and the words on the pages that are words only."""
import os

DOWNLOAD = "https://garden.yourmessagedelivered.com/download"


class MenuEntry:
    """One line of the menu: its title, and, until it is built, the tickets it waits on and what it will do."""

    def __init__(self, title, tickets="", will_do=""):
        self.title = title
        self.tickets = tickets
        self.will_do = will_do

    @property
    def built(self):
        return not self.tickets


# The log's own form, where every page leads back to (@hesco, 2026-12-21 01:46: "I need a direct way back to the
# logging tool straight from the 3-dot menu"). It opens no page of its own.
LOG = "Garden log"

MENU = (
    MenuEntry(LOG),
    MenuEntry(
        "Due this week",
        "#387",
        "What your plan has due today and over the next 7 days: seeds to start, beds to sow, seedlings to plant out, "
        "harvests to watch for. The same list as `garden plant next` on the desktop.",
    ),
    MenuEntry(
        "View plan",
        "#387, #392",
        "Your plan from the desktop, read-only. A switch shows it as it is, or with your wish list applied. The report "
        "shaped for the phone (`garden report build --phone`), and the calendar (`garden cal`).",
    ),
    MenuEntry("Sync desktop with phone"),
    MenuEntry(
        "Wish list",
        "#389",
        "Seeds you'd like: paste a link from a vendor's site, browse vendors and your plan, try a sample garden, and "
        "see the plan with your wishes applied. Sent to the desktop with a sync, where each wish becomes a variety "
        "in your plan, with 0 bags until you choose.",
    ),
    MenuEntry("Documentation"),
    MenuEntry("Configuration"),
    MenuEntry("garden-plan, the desktop app, explained"),
    MenuEntry("About"),
)

ABOUT = (
    "A Garden notebook that works with no network.",
    "This phone app is designed to work in tandem with garden-plan, a free desktop application for the people who "
    "put hands in dirt intent on feeding themselves and others.",
    "Download either or both at " + DOWNLOAD + ".",
)

DOCS_MISSING = (
    "This copy of the app was built without garden's documentation (phone/tools/build_docs.py puts it in). Read it "
    "at https://github.com/hesco/garden_plan/blob/master/docs/INDEX.md."
)

DESKTOP_EXPLAINED = (
    "garden-plan is the desktop half of garden: free, open source, for Linux and Windows.",
    "It keeps your plan: what you'll grow, in how many bags or beds, and when. From your site's frost dates it "
    "works out when to start seeds, sow, plant out and harvest, how much each planting should yield, and what it "
    "costs against what the food is worth.",
    "It builds a report of the season, a calendar you can import into your phone's calendar, and keeps your seed "
    "records: vendors, prices, and the lots you've bought or saved.",
    "This phone app is its notebook in the garden. What you record here goes to the desktop's log "
    "(`garden log import`), and harvests, sowings and plantings move your plan along there. Soon the plan will come "
    "back to the phone too, so the phone knows what's due.",
    "Download it at " + DOWNLOAD + ".",
)


def dust_page_lines(entry):
    """What an entry not built yet says on its page."""
    return (
        "Excuse our dust: this isn't built yet.",
        "What it will do: " + entry.will_do,
        "Follow it on GitHub: " + entry.tickets + " at github.com/hesco/garden_plan.",
    )


SYNC_COMING = (
    "Syncing itself is coming (#390): the log and the wish list go to the desktop, which moves your plantings "
    "along, and the updated plan comes back to the phone. For now this page finds your desktop."
)
SYNC_BY_HAND = (
    "Until then, carry the log by hand: export it to a file here, copy it to the desktop, and there run "
    "`garden log import FILE`."
)
SYNC_HOW = (
    "On the desktop, start garden's server: in the desktop window, turn on Sync; or in a terminal, "
    "`garden server run`. Then look again."
)
SETTINGS_COMING = "Settings of your own are coming (#393): text size, units, the date format, Everyday, handedness."


# The footer on every page (#403): three lines, then any a build adds (@hesco, 2026-12-19: "so with concierge
# versions, I can put my name and phone number on every page for follow-up, without adding that to the repo").
REPOSITORY = "https://github.com/hesco/garden_plan/blob/master/"
FOOTER = (
    ("garden %s: free and open source, for people feeding themselves and others.", None),
    ("Glad of it? Share your appreciation", REPOSITORY + "docs/app/funding.md"),
    ("Questions, ideas, something broken? Tell us", REPOSITORY + "docs/app/feedback.md"),
)
FOOTER_EXTRA_FILE = "footer_extra.txt"


def footer_extra_lines(resources_folder):
    """The lines a build added (resources/footer_extra.txt, never in the repository), or none."""
    try:
        with open(os.path.join(str(resources_folder), FOOTER_EXTRA_FILE), encoding="utf-8") as extra_file:
            return [line.rstrip() for line in extra_file if line.strip()]
    except OSError:
        return []
