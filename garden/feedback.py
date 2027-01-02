"""The window's Feedback page (#480): where to say it works, ask for a feature, report a bug, correct the plan for
your area, see what others want most, and say thanks. Each opens in the computer's own browser, never in the window
(the window shows garden's own pages only). Only these addresses can be opened this way."""
import webbrowser

from .db import GardenError

REPOSITORY = "https://github.com/hesco/garden_plan"

# (key, the question, what to do, where): in @hesco's order (in chat, 2026-12-21 14:35)
OPTIONS = [
    ("works", "Does this application work for you?", "Let us know",
     REPOSITORY + "/issues/new?template=4_works_on_my_platform.yml"),
    ("idea", "Have a great idea for improving this tool?", "Ask for a new feature",
     REPOSITORY + "/issues/new?template=1_ticket.yml"),
    ("bug", "Found a bug?", "They don't report themselves",
     REPOSITORY + "/issues/new?template=2_something_broke.yml"),
    ("area", "Is the plan wrong for your area?", "Tell us what you know to be right",
     REPOSITORY + "/issues/new?template=3_wrong_for_my_area.yml"),
    ("votes", "What do other gardeners want most?", "See the most-voted ideas, and add your vote",
     REPOSITORY + "/issues?q=is%3Aissue%20is%3Aopen%20sort%3Areactions-%2B1-desc"),
    ("thanks", "Want to say thanks?", "We have ways for you to do that as well",
     REPOSITORY + "/blob/master/docs/app/funding.md"),
]

# The menu's other pages on GitHub (#489): the documentation library, and how to contribute.
ELSEWHERE = {
    "index": REPOSITORY + "/blob/master/docs/INDEX.md",
    "contribute": REPOSITORY + "/blob/master/docs/CONTRIBUTING.md",
}

ADDRESSES = dict({key: address for key, _, _, address in OPTIONS}, **ELSEWHERE)


def open_option(key, opener=None):
    """Open one of the Feedback page's addresses in the computer's browser. Returns the address."""
    if key not in ADDRESSES:
        raise GardenError("no feedback option %r; the options: %s" % (key, ", ".join(ADDRESSES)))

    address = ADDRESSES[key]
    (opener or webbrowser.open)(address)
    return address
