"""The desktop window's size and place (#483): recorded when it closes cleanly, offered back when it opens. Kept in this
computer's garden settings (with the list of your gardens), not in a garden: a garden folder can be shared or synced
between computers whose screens differ (Q1's lean). Restoring is always offered, never done by itself."""
import datetime

from . import gardens
from .db import GardenError

NUMBERS = ("x", "y", "width", "height")


def record(geometry):
    """Keep the window's last size and place: x, y, width, height (physical pixels), maximized, screen (its name)."""
    kept = {}
    for name in NUMBERS:
        try:
            kept[name] = int(geometry[name])
        except (KeyError, TypeError, ValueError):
            raise GardenError("the window's %s must be a whole number" % name)

    if kept["width"] < 200 or kept["height"] < 150:
        raise GardenError("a window %d × %d is too small to restore" % (kept["width"], kept["height"]))

    kept["maximized"] = bool(geometry.get("maximized"))
    kept["screen"] = str(geometry.get("screen") or "")
    kept["recorded_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    settings = gardens.user_settings()
    settings["window"] = kept
    gardens.save_user_settings(settings)
    return kept


def note_screens(screens):
    """The screens connected now ([{"name"}, ...]), as the window reports them when it starts."""
    settings = gardens.user_settings()
    settings["screens"] = sorted({str(screen.get("name") or "") for screen in screens or []})
    gardens.save_user_settings(settings)
    return settings["screens"]


def offer():
    """What the window can offer to restore: the recorded geometry, and whether its screen is connected now (None when
    the window hasn't said which screens are). {"recorded": None} when nothing has been recorded."""
    settings = gardens.user_settings()
    recorded = settings.get("window")
    if not recorded:
        return {"recorded": None, "screen_connected": None}

    screens = settings.get("screens")
    connected = None if screens is None else (recorded.get("screen") or "") in screens
    return {"recorded": recorded, "screen_connected": connected}
