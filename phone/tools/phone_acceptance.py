#!/usr/bin/env python3
"""Acceptance tests for the Android app on a real phone or an emulator, driven through adb: every kind of log entry
garden knows, made through the app's own screens, with TAP output (#359). Notes at the bottom.

    python3 phone/tools/phone_acceptance.py               # from a garden checkout, the phone plugged in
    python3 phone/tools/phone_acceptance.py --only purchase,harvest
    python3 phone/tools/phone_acceptance.py --list        # the plan, touching nothing
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree

CHECKOUT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [CHECKOUT, os.path.join(CHECKOUT, "phone", "src")]

from garden_phone import notebook, pages  # noqa: E402

PACKAGE = "io.github.hesco.garden_phone"
RECOVERY = "https://github.com/hesco/garden_plan/blob/master/docs/app/install_phone.md#if-it-wont-install-or-wont-start"
ADB = os.environ.get("ADB", "adb")
SCREEN_FILE = "/sdcard/garden_acceptance_screen.xml"
MARKER = "acceptance " + datetime.datetime.now().strftime("%H%M%S")
TEXT_VALUE = "test"
NUMBER_VALUE = "1"
CROP_TYPED = "kale"
WAIT_FOR_START = 90
SETTLE = 1.0


class Screen:
    """What's on the phone's screen now: every view with its text, class and bounds, from uiautomator's dump."""

    def __init__(self, xml_text, height):
        self.height = height
        self.nodes = []
        for node in ElementTree.fromstring(xml_text).iter("node"):
            left, top, right, bottom = (int(number) for number in re.findall(r"\d+", node.get("bounds", "[0,0][0,0]")))
            self.nodes.append({"text": node.get("text") or "", "class": node.get("class") or "",
                               "description": node.get("content-desc") or "",
                               "package": node.get("package") or "", "bounds": (left, top, right, bottom)})

    def find(self, text, exact=True, kind=None):
        for node in self.nodes:
            matches = same(node["text"], text) if exact else text.casefold() in " ".join(node["text"].split()).casefold()
            if matches and (kind is None or node["class"].endswith(kind)):
                return node
        return None

    def starting(self, prefix):
        return [node for node in self.nodes if node["text"].casefold().startswith(prefix.casefold())]

    def in_row_of(self, label_node, kind):
        """The view of a kind (EditText, Button) on the same row as a label, to its right: the nearest one whose
        height overlaps the label's. (A one-line label sits at the top of a taller field, so its middle can be
        above the field.)"""
        left, top, right, bottom = label_node["bounds"]
        candidates = []
        for node in self.nodes:
            node_left, node_top, node_right, node_bottom = node["bounds"]
            overlaps = node_top < bottom and top < node_bottom
            if node["class"].endswith(kind) and overlaps and node_left >= right - 4:
                candidates.append((node_left - right, node))
        return min(candidates, key=lambda pair: pair[0])[1] if candidates else None

    def visible(self, node):
        """On screen enough to tap: uiautomator clips a view's bounds to what shows, so a view half under the edge
        is still tappable at its middle. (The last button of a page sits at the very bottom, never above 85%.)"""
        top, bottom = node["bounds"][1], node["bounds"][3]
        middle = (top + bottom) // 2
        return bottom - top >= 20 and 0 < middle < self.height * 0.95


def same(shown, expected):
    """Android draws button text in capitals (SAVE, ←  BACK): compare without case. The app wraps long text to the
    screen (#388), so line breaks compare as spaces."""
    return " ".join(shown.split()).casefold() == " ".join(expected.split()).casefold()


def adb(*arguments):
    """One adb command; a minute at most, so a stalled phone or emulator ends the run instead of hanging it."""
    try:
        result = subprocess.run([ADB] + list(arguments), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return ""
    return result.stdout


def screen_height():
    size = re.findall(r"(\d+)x(\d+)", adb("shell", "wm", "size"))
    return int(size[-1][1]) if size else 2000


def screen_width():
    size = re.findall(r"(\d+)x(\d+)", adb("shell", "wm", "size"))
    return int(size[-1][0]) if size else 1000


def look(settle=SETTLE):
    time.sleep(settle)
    for attempt in range(5):
        adb("shell", "uiautomator", "dump", SCREEN_FILE)
        xml_text = adb("exec-out", "cat", SCREEN_FILE)
        if "<hierarchy" in xml_text:
            return Screen(xml_text, HEIGHT)
        time.sleep(1)
    raise RuntimeError("couldn't read the phone's screen (uiautomator dump)")


def tap(node):
    left, top, right, bottom = node["bounds"]
    adb("shell", "input", "tap", str((left + right) // 2), str((top + bottom) // 2))


def scroll(down=True):
    middle = str(WIDTH // 2)
    low, high = str(int(HEIGHT * 0.70)), str(int(HEIGHT * 0.30))
    adb("shell", "input", "swipe", middle, low if down else high, middle, high if down else low, "300")


def at_the_top(screen):
    """The page's own header (the logo's 'garden') shows near the top of the screen only when scrolled to the top."""
    # Exactly "garden", in lower case: the app bar's title, "Garden", is always on screen and would always match.
    headers = [node for node in screen.nodes if node["text"] == "garden" and node["class"].endswith("TextView")]
    return any(node["bounds"][1] < screen.height * 0.25 for node in headers)


def scroll_to_top():
    """Slow swipes up until the page's header shows, six at most: a quick fling overshoots, and can land as a tap
    (run 50587501973). A page already at the top costs one look, not six swipes."""
    if at_the_top(look(0.3)):
        return
    for times in range(3):
        scroll(down=False)
        scroll(down=False)
        if at_the_top(look(0.3)):
            return


def find_on_page(text, exact=True, kind=None):
    """Scroll from the top until a view with this text is on screen; None if the page hasn't one."""
    scroll_to_top()
    for times in range(12):
        screen = look()
        node = screen.find(text, exact, kind)
        if node and screen.visible(node):
            return screen, node
        scroll(down=True)
    return look(), None


def keyboard_shown():
    state = adb("shell", "dumpsys", "input_method")
    return "mInputShown=true" in state or "isInputViewShown=true" in state


def hide_keyboard():
    if keyboard_shown():
        adb("shell", "input", "keyevent", "4")


def type_text(value):
    escaped = re.sub(r"([\\'\"()&<>;|*$!?#])", r"\\\1", value).replace(" ", "%s")
    adb("shell", "input", "text", escaped)


def fill(label, value):
    """Type into the field on a label's row. The label is a TextView: Android's capitals make the Kind button RAIN
    match the label Rain otherwise."""
    screen, label_node = find_on_page(label, kind="TextView")
    field = screen.in_row_of(label_node, "EditText") if label_node else None
    if field is None:
        describe_row(screen, label, label_node)
        return False
    tap(field)
    time.sleep(0.5)
    type_text(value)
    hide_keyboard()
    return True


def describe_row(screen, label, label_node):
    """When a field isn't found: what is on the screen near its label, as TAP comments, to read in the log."""
    print("# no field for %r; label %s" % (label, label_node["bounds"] if label_node else "not on screen"))
    for node in screen.nodes:
        if node["text"] or node["class"].endswith(("EditText", "Button", "Switch")):
            print("#   %-28s %-22r %s" % (node["class"].split(".")[-1], node["text"][:22], node["bounds"]))
    sys.stdout.flush()


def press(label, value):
    """Tap the button on a label's row (Kind, Category …), then a choice on the page it opens. A tap made while
    the page is still settling can be lost, so a choice still on screen afterwards is tapped once more."""
    screen, label_node = find_on_page(label, kind="TextView")
    button = screen.in_row_of(label_node, "Button") if label_node else None
    if button is None:
        return False
    tap(button)
    for name in value if isinstance(value, (list, tuple)) else [value]:
        page, choice = find_on_page(name, kind="Button")
        if choice is None:
            return False
        tap(choice)
        still_there = look().find(name, kind="Button")
        if still_there is not None and still_there["bounds"] == choice["bounds"]:
            tap(still_there)
    return True


def press_text(text, exact=True):
    screen, node = find_on_page(text, exact, kind="Button")
    if node is None:
        return False
    tap(node)
    return True


STATUS_PREFIXES = ("Saved:", "Corrected:", "Withdrawn:", "Copied", "Correcting:", "Exported to")


def status_line():
    """The form's status line: above the scrolling form, so one look finds it (#388)."""
    screen = look()
    for prefix in STATUS_PREFIXES:
        found = screen.starting(prefix)
        if found:
            return " ".join(found[0]["text"].split())
    return ""


def open_menu(title):
    """The app bar's three dots, then an entry by its title."""
    screen = look()
    dots = next((node for node in screen.nodes if node["description"] == "More options"), None)
    if dots is None:
        return False
    tap(dots)
    entry = look().find(title)
    if entry is None:
        return False
    tap(entry)
    return True


def first_button():
    buttons = [node for node in look().nodes if node["class"].endswith("Button")]
    return buttons[0]["text"] if buttons else ""


def on_the_form():
    """The app is showing and has no Back button: every page but the form leads with Back. Looked for from the top
    of the page, where Back is, since a long page scrolled down hides it."""
    scroll_to_top()
    screen = look()
    showing = any(node["package"] == PACKAGE for node in screen.nodes)
    back = any(node["class"].endswith("Button") and node["text"].casefold().endswith("back") for node in screen.nodes)
    return showing and not back


def check_menu_entry(entry):
    """A menu entry opens its page, Back leads it, and Back returns to the form; returns what went wrong, or None."""
    if not open_menu(entry.title):
        return "no menu entry %r" % entry.title
    screen = look()
    if screen.find(entry.title) is None:
        return "its page has no title %r" % entry.title
    if not entry.built and screen.find("Excuse our dust: this isn't built yet.") is None:
        return "no dust notice"
    too_wide = text_past_the_edge(screen)
    if too_wide:
        return "text runs past the screen's edge: %r" % too_wide[0]["text"][:40]
    back = first_button()
    if not back.casefold().endswith("back"):
        return "first button reads %r" % back
    press_text(back)
    if not on_the_form():
        return "Back didn't return to the form"
    return None


def check_garden_log_entry():
    """Garden log, first in the menu, goes straight back to the form from a page over it; returns what went wrong."""
    if not open_menu("About"):
        return "no menu entry 'About'"
    if not open_menu(pages.LOG):
        return "no menu entry %r" % pages.LOG
    if not on_the_form():
        return "Garden log didn't return to the form"
    return None


def text_past_the_edge(screen):
    """The app's text views that reach the screen's right edge: uiautomator clips a view to the screen, so text laid
    out wider than the screen ends exactly there, where the page's margin should have kept it (#388)."""
    return [node for node in screen.nodes
            if node["package"] == PACKAGE and node["class"].endswith("TextView") and node["text"]
            and node["bounds"][2] >= WIDTH]


def check_sync_finds(garden_name):
    """Sync announces its port and finds a garden answering on the network; returns what went wrong, or None."""
    return_to_form()
    if not open_menu("Sync desktop with phone"):
        return "no Sync in the menu"
    if look().find("Looking for garden on port", exact=False) is None and look().find("Found", exact=False) is None:
        return "Sync didn't say which port it scans"

    deadline = time.time() + 30
    while time.time() < deadline:
        if look(2).find("Found %s" % garden_name, exact=False):
            return_to_form()
            return None
    shown = [node["text"] for node in look().nodes if node["text"]][:8]
    return_to_form()
    return "not found within 30s; the page shows %r" % shown


def start_app():
    adb("shell", "am", "force-stop", PACKAGE)
    adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1")
    deadline = time.time() + WAIT_FOR_START
    while time.time() < deadline:
        try:
            screen = look(2)
        except RuntimeError:
            continue
        if screen.find("Kind"):
            return True
    return False


def return_to_form():
    """Back to the form from wherever a failed check left the app, so one miss doesn't fail every check after it.
    Android's Back, which on the form would leave the app, so the form is checked first."""
    for times in range(6):
        if on_the_form():
            return True
        adb("shell", "input", "keyevent", "4")
    return on_the_form()


def make_entry(kind_name):
    """Make one entry of a kind through the app's screens; returns what went wrong, or None."""
    return_to_form()
    group = group_of(kind_name)
    if not press("Kind", [group, kind_name]):
        describe_row(look(), "Kind / %s / %s" % (group, kind_name), None)
        return "couldn't choose %s / %s" % (group, kind_name)

    for detail in notebook.extra_details(kind_name):
        label = notebook.detail_label(detail)
        if detail.choices:
            if not press(label, detail.choices[0]):
                return "couldn't choose %s" % label
        elif detail.kind == "flag":
            continue
        elif not fill(label, NUMBER_VALUE if detail.kind == "number" else TEXT_VALUE):
            return "no field for %s" % label

    names = {detail.name for detail in journal_kind(kind_name).details}
    if "variety" in names:
        if not fill("Crop", CROP_TYPED):
            return "no Crop field"
        if not press_text("Kale", exact=False):
            return "Crop offered nothing for %r" % CROP_TYPED
    if "quantity" in names and not fill("Amount", NUMBER_VALUE):
        return "no Amount field"
    if not fill("Note", MARKER):
        return "no Note field"

    if not press_text("Save"):
        return "no Save button"
    line = status_line()
    if not line.startswith("Saved:") or kind_name not in line:
        return "status says %r" % line
    return None


def group_of(kind_name):
    for title in notebook.entry_groups()[1:]:
        if kind_name in notebook.entry_types_in(title):
            return title
    return notebook.EVERYDAY


def journal_kind(kind_name):
    return notebook.journal.entry_type(kind_name)


def listed(text):
    screen, node = find_on_page(text, exact=False, kind="Button")
    return node is not None


def withdraw_test_entries():
    """Withdraw every entry this run made (its note carries MARKER): they leave the log, stay in its history."""
    withdrawn = 0
    for times in range(60):
        if not press_text(MARKER, exact=False):
            break
        if not press_text("Withdraw it", exact=False):
            break
        withdrawn += 1
    return withdrawn


class Tap:
    """TAP output: `ok N - …`, `not ok N - … # reason`."""

    def __init__(self, planned):
        self.number = 0
        self.failed = 0
        print("1..%d" % planned)

    def check(self, passed, description, reason=""):
        self.number += 1
        self.failed += 0 if passed else 1
        print("%s %d - %s%s" % ("ok" if passed else "not ok", self.number, description,
                                "" if passed else "  # " + reason))
        if not passed:
            explain_failure()
        sys.stdout.flush()


def explain_failure():
    """After a miss: what's on the screen, and what the app's Python said (its errors land in logcat), as TAP
    comments, so a run on GitHub can be read without its artifacts."""
    try:
        screen = look(0.5)
        for node in screen.nodes:
            if node["text"]:
                print("#   screen: %-10s %r" % (node["class"].split(".")[-1], node["text"][:60]))
    except RuntimeError:
        print("#   screen: unreadable")

    said = adb("logcat", "-d", "-t", "400", "python.stderr:W", "*:S")
    for line in said.splitlines()[-25:]:
        print("#   python: " + line[-150:])
    adb("logcat", "-c")


def main():
    parser = argparse.ArgumentParser(description="garden's Android app, tested on a phone through adb")
    parser.add_argument("--only", help="kinds to test, comma-separated (default: every kind)")
    parser.add_argument("--list", action="store_true", help="print the plan; touch nothing")
    parser.add_argument("--keep", action="store_true", help="leave the test entries in the phone's log")
    parser.add_argument("--expect-garden", metavar="NAME",
                        help="a garden of this name answers on the network: Sync must find it (#390)")
    options = parser.parse_args()

    kinds = list(notebook.journal.ENTRY_TYPES)
    if options.only:
        kinds = [name for name in options.only.split(",") if name in notebook.journal.ENTRY_TYPES]
    if options.list:
        for name in kinds:
            fields = [notebook.detail_label(detail) for detail in notebook.extra_details(name)]
            print("%-11s %-24s %s" % (name, group_of(name), ", ".join(fields) or "-"))
        return 0

    if adb("get-state").strip() != "device":
        print("1..0 # SKIP no phone: adb sees no device (USB debugging on? the phone unlocked?)")
        return 0
    if PACKAGE not in adb("shell", "pm", "list", "packages", PACKAGE):
        print("1..0 # SKIP the app isn't installed on the phone (%s); to install it, or if it won't: %s"
              % (PACKAGE, RECOVERY))
        return 0

    pages_to_check = [entry for entry in pages.MENU if entry.title != pages.LOG]
    tap_output = Tap(len(kinds) + len(pages_to_check) + 8 + (1 if options.expect_garden else 0))
    started = start_app()
    tap_output.check(started, "the app starts and shows its form", "no Kind field within %ds" % WAIT_FOR_START)
    if not started:
        print("Bail out! the app didn't start: what to do, %s" % RECOVERY)
        return 1

    press("Kind", [])
    screen = look()
    buttons = [node for node in screen.nodes if node["class"].endswith("Button")]
    first = buttons[0]["text"] if buttons else ""
    tap_output.check(first.casefold().endswith("back") and first[:1] in "←→",
                     "a choice page leads with Back, its arrow first", "first button reads %r" % first)
    press_text("Back", exact=False)

    for entry in pages_to_check:
        problem = check_menu_entry(entry)
        tap_output.check(problem is None, "menu, %s: its page leads with Back, which returns to the form" % entry.title,
                         problem or "")

    problem = check_garden_log_entry()
    tap_output.check(problem is None, "menu, %s: straight back to the form from a page over it" % pages.LOG,
                     problem or "")

    if options.expect_garden:
        problem = check_sync_finds(options.expect_garden)
        tap_output.check(problem is None, "Sync says which port it scans, and finds %r on the network"
                         % options.expect_garden, problem or "")

    save_row = look()
    save = save_row.find("Save", kind="Button")
    beside = [node for node in save_row.nodes if node["class"].endswith("Button") and save
              and node is not save and node["bounds"][1] == save["bounds"][1]]
    tap_output.check(save is not None and not beside, "Save stands alone; nothing is beside it",
                     "beside Save: %r" % [node["text"] for node in beside])

    for name in kinds:
        problem = make_entry(name)
        if problem is None and not listed(MARKER):
            problem = "saved, but not under Latest entries"
        tap_output.check(problem is None, "%s: made through the app, saved, listed" % name, problem or "")

    return_to_form()
    corrected = press_text(MARKER, exact=False) and press_text("Correct it", exact=False)
    corrected = corrected and fill("Note", " corrected") and press_text("Save correction")
    tap_output.check(corrected and status_line().startswith("Corrected:"),
                     "tapping an entry, Correct it: Save replaces it", status_line())

    return_to_form()
    copied = press_text(MARKER, exact=False) and press_text("Copy it", exact=False)
    tap_output.check(copied and status_line().startswith("Copied"),
                     "tapping an entry, Copy it: the form is filled in for a new one", status_line())

    return_to_form()
    exported = open_menu("Sync desktop with phone") and press_text("Export the log", exact=False)
    named = "garden-log_phone" in status_line().replace(" ", "")
    tap_output.check(exported and named, "Export the log, on the Sync page, writes a file and returns to the form",
                     "no file named on the screen")

    if options.keep:
        tap_output.check(True, "test entries kept (--keep)")
    else:
        withdrawn = withdraw_test_entries()
        tap_output.check(withdrawn > 0 and not listed(MARKER),
                         "the run's own entries withdrawn (%d)" % withdrawn, "some are still listed")

    return 1 if tap_output.failed else 0


HEIGHT = 2000
WIDTH = 1000

if __name__ == "__main__":
    if "--list" not in sys.argv:
        HEIGHT, WIDTH = screen_height(), screen_width()
    sys.exit(main())

# phone_acceptance.py: garden's Android app, tested through its own screens on a phone or an emulator.
#
# What it covers
#   Every kind in garden's own list (garden/journal.py, `garden log types`), each made the way a gardener would: the
#   Kind button, its group, the kind; every field the kind adds (notebook.extra_details, the same code the app uses to
#   draw them); a crop found by typing; an amount; a note; Save. Then: the entry is listed; Back leads every choice
#   page; Correct it, Copy it, Export the log; and the run's own entries withdrawn. A new kind in garden is tested
#   without a change here.
# How it sees the screen
#   `adb shell uiautomator dump`: every view's text, class and bounds. A field is the EditText on its label's row; a
#   choice is a Button by its text. Pages longer than the screen are scrolled until the view is visible.
# Your log
#   Each test entry's note carries MARKER ("acceptance HHMMSS"), and they're withdrawn at the end (they stay in the
#   history, as any withdrawn entry does). --keep leaves them.
# The menu (#388)
#   Every entry in pages.MENU (the app's own list): opened from the app bar's three dots ("More options"), its page
#   titled, a dust notice where it isn't built, no text running past the screen's edge (Toga's labels don't wrap:
#   the app wraps them), Back first, and Back returning to the form. Export the log is checked
#   on the Sync page, where it lives now (@hesco, 2026-12-20), and Save is checked to stand alone.
# Needs
#   adb, the phone with USB debugging on and this computer allowed, the app installed, the screen unlocked and awake
#   (Settings, Developer options, Stay awake helps), and this checkout's garden/ and phone/src (for the kinds).
