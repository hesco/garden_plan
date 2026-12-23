"""When garden hits a bug (#363): a plain message instead of a traceback, the traceback saved to a file, and how to
report it. The command line and the window (`garden serve`, the desktop app) both use it, so neither shows a
traceback to a gardener. Nothing here sends anything anywhere: reporting is the gardener's choice."""
import datetime
import os
import platform
import sys
import traceback

from . import paths, version

REPORT_FORM = "https://github.com/hesco/garden_plan/issues/new?template=2_something_broke.yml"
TRACEBACK_VARIABLE = "GARDEN_TRACEBACK"


def wants_traceback(verbose=False):
    """-v, or GARDEN_TRACEBACK=1: print the traceback itself too, for developers and tests."""
    return bool(verbose) or os.environ.get(TRACEBACK_VARIABLE, "") not in ("", "0")


def crash_folder(data_folder=None):
    """The garden's local/crashes folder, or the user's cache folder when there's no garden to put it in."""
    if data_folder and os.path.isdir(data_folder):
        return os.path.join(data_folder, "local", "crashes")
    return os.path.join(paths.user_cache_dir(), "crashes")


def last_line(problem):
    """The error's last line, as a traceback ends: its type and message."""
    text = str(problem).strip().splitlines()
    return "%s: %s" % (type(problem).__name__, text[-1]) if text else type(problem).__name__


def save(problem, doing, data_folder=None, now=None):
    """Write the traceback, with garden's version, Python's, the platform and what garden was doing, to
    local/crashes/<UTC time>.txt; return its path, or None when it couldn't be written."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    folder = crash_folder(data_folder)
    path = os.path.join(folder, now.strftime("%Y-%m-%dT%H%M%SZ") + ".txt")
    details = [
        "garden hit a bug while %s" % doing,
        "time (UTC): %s" % now.isoformat(timespec="seconds"),
        "garden: %s" % version.describe(),
        "python: %s" % sys.version.split()[0],
        "platform: %s" % platform.platform(),
        "",
        "".join(traceback.format_exception(type(problem), problem, problem.__traceback__)),
    ]
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as crash_file:
            crash_file.write("\n".join(details))
    except OSError:
        return None
    return path


def message_lines(problem, doing, saved_path, way_round=None):
    """The plain message: what garden was doing, that it's garden's bug, the error's last line, where the details
    are, a way round when there is one, and how to report it."""
    lines = ["garden hit a bug while %s. This is a bug in garden, not something you did." % doing,
             "The error: %s" % last_line(problem)]
    if saved_path:
        lines.append("The details are saved in %s" % saved_path)
    lines.append(way_round or "Meanwhile, `garden doctor` checks your installation and your garden.")
    lines.append("Please tell us: %s and attach that file. Nothing from your garden is sent unless you choose to add "
                 "it." % REPORT_FORM)
    return lines


def handle(problem, doing, data_folder=None, way_round=None):
    """Save the details and return the plain message's lines, and where they were saved (or None)."""
    saved_path = save(problem, doing, data_folder)
    return message_lines(problem, doing, saved_path, way_round), saved_path

# crash.py: a bug in garden, shown plainly and kept for a report (#363).
#
# save
#   Everything a developer needs to find the bug, in one file the gardener can read before attaching it: no data
#   from the garden itself, only what garden was doing and where in its code it failed.
# message_lines
#   Rule 9: tell the gardener what happened and what to do next, never a wall of Python.
