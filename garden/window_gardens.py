"""The gardens a window can show (#352): which one it shows, the samples it offers, and making or opening one.

`garden serve` and the desktop app keep a WindowGarden: the data folder its pages and API work on, or None on a first
run, before any garden exists. These functions change it; they never print and never prompt (#25)."""
import os

from . import config, gardens, init, paths, samples, workspace
from .db import GardenError


class WindowGarden:
    """The garden a window shows: its data folder, or None until one is made or opened."""

    def __init__(self, data_folder=None, desktop=False):
        self.data_folder = data_folder
        # True in the desktop app's window (garden_desktop.py), where the pages offer to restore its size (#483)
        self.desktop = desktop

    def require(self):
        """The data folder; GardenError when no garden is open yet, saying where to make one."""
        if not self.data_folder:
            raise GardenError("no garden is open yet: start from a sample, or make your own, on the Gardens page")
        return self.data_folder


def data_folder_of(garden_folder):
    """A garden's data folder: where its garden.toml says, as `garden` itself finds it from inside the folder."""
    data_folder, _workspace, _how = paths.resolve(cwd=garden_folder)
    return data_folder


def samples_offered():
    """[{kind, title, purpose}]: the sample gardens a first run offers, in the order they're listed."""
    return [{"kind": kind, "title": samples.display_name(kind), "purpose": samples.PURPOSE[kind]}
            for kind in samples.KINDS]


def questions(answers_so_far=None):
    """init's questions, with the defaults it would suggest from the answers given so far ({key: value}; a postal
    code suggests the frost dates): [{key, label, default, choices, looked_up}]."""
    suggested = init.suggested_defaults(dict(answers_so_far or {}))["values"]
    return [{"key": question.key, "label": question.label, "default": suggested.get(question.key),
             "choices": question.choices, "looked_up": question.looked_up} for question in init.QUESTIONS]


def gardens_for_window(window):
    """Every garden, as `garden gardens list` gives them, each saying whether the window shows it."""
    showing = os.path.abspath(os.path.dirname(window.data_folder)) if window.data_folder else None
    listed = gardens.all_gardens()
    for garden in listed:
        garden["shown"] = showing is not None and os.path.abspath(garden["folder"]) == showing
    return listed


def start_from_sample(window, kind):
    """Make the sample garden `kind` (again, over an earlier copy of the same sample) and show it in the window.

    A sample borrows the site of your default garden when there is one; it never becomes the default itself."""
    default = gardens.default_folder()
    borrow_from = default if default and os.path.isfile(os.path.join(default, paths.CONFIG_NAME)) else None

    sample = samples.make_sample(kind, replace=True, borrow_from=borrow_from)
    window.data_folder = sample["data"]

    harvest = dict(sample["harvest"])
    for key in ("lb", "lb_in_season"):
        if isinstance(harvest.get(key), float):
            harvest[key] = round(harvest[key], 1)

    return {"name": sample["name"], "folder": sample["folder"], "purpose": sample["purpose"],
            "plantings": len(sample["plantings"]), "harvest": harvest,
            "too_late": [late.crop for late in sample["too_late"]]}


def make_own_garden(window, answers=None, name=None):
    """Make a garden of your own from init's answers ({key: value}; the rest get their suggested defaults), make it
    the default, and show it in the window."""
    target, display_name = init.garden_target(name or None)
    if os.path.exists(os.path.join(target, paths.CONFIG_NAME)):
        raise GardenError("%s is already a garden: open it from the list instead" % display_name)
    taken = name_taken_because(display_name) if name else None
    if taken:
        raise GardenError("%s. A free name: %s" % (taken, free_name_like(display_name)))

    got, notes = init.complete_answers(dict(answers or {}))
    got["garden.name"] = display_name
    made = workspace.create(target, got, set_default=True)
    window.data_folder = made["data"]

    return {"name": display_name, "folder": target, "data": made["data"], "year": made["year"],
            "notes": [str(note) for note in notes]}


def name_check(name):
    """{"name", "free", "why", "suggestion"}: whether a new garden can take this name (no garden in your list, and no
    garden folder, already has it), and a free one to suggest (#482: Ctrl-Shift-S)."""
    name = (name or "").strip()
    why = name_taken_because(name) if name else "give the garden a name"
    return {"name": name, "free": why is None, "why": why, "suggestion": free_name_like(name or "garden")}


def name_taken_because(name):
    """Why a new garden can't be called name, or None when it can."""
    if not paths.is_garden_name(name):
        return "a name, not a folder: no / or ~ in it"

    slug = paths.garden_slug(name)
    taken = {garden["name"] for garden in gardens.all_gardens()}
    taken |= {paths.garden_slug(garden["display_name"]) for garden in gardens.all_gardens()}
    if slug in taken:
        return "%s is already one of your gardens" % name

    target, _ = init.garden_target(name)
    if os.path.exists(target):
        return "%s already exists" % target
    return None


def free_name_like(base):
    """base itself when free, else "base 2", "base 3", ...: a name for a new garden that no garden has."""
    base = base.strip() or "garden"
    if name_taken_because(base) is None:
        return base

    number = 2
    while name_taken_because("%s %d" % (base, number)) is not None:
        number += 1
    return "%s %d" % (base, number)


# What a copy leaves behind (#482, Save As): the old garden's own history, its outputs and its crash notes. The copy
# starts its own history from where the plan stands now.
NOT_COPIED = ("history.git", "out", "crashes", "backup", ".history-pending.json", ".history-unavailable-warned")


def save_as(window, name):
    """Ctrl-Shift-S (#482): the garden shown now, plan and all, copied to a new garden called name, which becomes the
    default and is shown in the window (@hesco, in chat, 2026-12-21 15:52: "the usual save-as behavior")."""
    import re
    import shutil

    source_data = window.require()
    source_folder = os.path.dirname(os.path.abspath(source_data))
    taken = name_taken_because(name or "")
    if not name or taken:
        raise GardenError("%s. A free name: %s" % (taken or "give the garden a name", free_name_like(name or "garden")))

    target, display_name = init.garden_target(name)
    shutil.copytree(source_folder, target, ignore=shutil.ignore_patterns(*NOT_COPIED))

    # the copy's own name, in its garden.toml; the rest of the file, comments and all, as it was
    config_path = os.path.join(target, paths.CONFIG_NAME)
    with open(config_path, encoding="utf-8") as config_file:
        text = config_file.read()
    named = re.sub(r'(?m)^(\[garden\][^\[]*?^name\s*=\s*).*$', lambda match: match.group(1) + config._q(display_name),
                   text, count=1)
    if named == text:
        named = text.replace("[garden]\n", "[garden]\nname = %s\n" % config._q(display_name), 1)
    with open(config_path, "w", encoding="utf-8") as config_file:
        config_file.write(named)

    list_name = gardens.add(target)
    gardens.make_default(list_name)
    window.data_folder = data_folder_of(target)
    return {"name": display_name, "folder": target, "data": window.data_folder,
            "copied_from": gardens.display_name(source_folder)}


# The sample the tour shows when the garden in the window is your own: four seasons, so every page has something.
TOUR_SAMPLE = "four-season"


def tour_offer_due(window):
    """True when the window shows a garden and this computer's windows have not offered the tour yet (#546): someone
    whose garden was made before the window first opened (by the command line, or a try shell) is offered it once,
    at the top of the page, rather than having it start by itself (@hesco, in chat, 2026-12-24 11:28: "(b)")."""
    if not window.data_folder:
        return False
    settings = gardens.user_settings()
    offered = settings.get("tour", {}).get("offered")
    # before 0.92.14 the answer was kept beside the window's size and place, which the window replaces when it closes
    offered_before = settings.get("window", {}).get("tour_offered")
    return not (offered is True or offered_before is True)


def tour_offered():
    """Remember, for every window on this computer, that the tour has been offered: taken, declined or started. Kept
    in a [tour] table of its own: [window] is the window's size and place, which the window rewrites when it closes
    (#483; @hesco, in chat, 2026-12-24 23:53: "I'm offered a tour, but no choice about the size and placement")."""
    settings = gardens.user_settings()
    settings.setdefault("tour", {})["offered"] = True
    gardens.save_user_settings(settings)


def tour_start(window):
    """Take the tour on a sample garden (@hesco, in chat, 2026-12-21 16:53): when the window shows a garden of your
    own, switch to a sample (one you have, else the four-season one, made now), and say which garden to come back to.
    Your garden is left as it is. Starting it counts as the tour offered (#546). {"switched", "from", "to"}."""
    tour_offered()
    shown_folder = os.path.dirname(os.path.abspath(window.data_folder)) if window.data_folder else None
    if shown_folder and samples.is_sample_folder(shown_folder):
        return {"switched": False, "from": None, "to": gardens.display_name(shown_folder)}

    coming_back_to = gardens.display_name(shown_folder) if shown_folder else None
    have = [garden for garden in gardens.all_gardens()
            if garden["exists"] and samples.is_sample_folder(garden["folder"])]
    have.sort(key=lambda garden: garden["display_name"] != samples.SAMPLE_PREFIX + TOUR_SAMPLE)
    if have:
        window.data_folder = data_folder_of(have[0]["folder"])
        to = have[0]["display_name"]
    else:
        to = start_from_sample(window, TOUR_SAMPLE)["name"]

    return {"switched": True, "from": coming_back_to, "to": to}


def tour_end(window, back_to):
    """After the tour, show the garden it started from again."""
    if not back_to:
        return {"back_to": None}
    return {"back_to": open_garden(window, back_to)["display_name"]}


def open_garden(window, name, make_default=False):
    """Show the garden called name in the window; also make it the default with make_default."""
    garden = gardens.find(name)
    if not garden["exists"]:
        raise GardenError("%s is in your list, but its folder %s has no garden in it" % (name, garden["folder"]))

    window.data_folder = data_folder_of(garden["folder"])
    if make_default:
        gardens.make_default(garden["name"])

    return {"name": garden["name"], "display_name": garden["display_name"], "folder": garden["folder"],
            "default": make_default or garden["default"]}

# window_gardens.py: which garden a window shows, and the first run's choices.
#
# WindowGarden
#   One per server: `garden serve` starts it on the garden it was given; the desktop app on its default garden, or
#   on none at a first run. Every page and API route reads its data_folder per request, so opening another garden
#   takes effect at once, without restarting.
# start_from_sample
#   samples.make_sample with replace=True: trying a sample again makes it afresh. Samples never become the default,
#   so a gardener's own garden is never displaced by trying one.
# make_own_garden
#   init's complete_answers, as `garden init --yes` and a GUI's form use: what's given is validated, the rest
#   suggested from it (a postal code's frost dates among them).
