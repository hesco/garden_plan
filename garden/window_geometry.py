"""The desktop window's size and place (#483): recorded when it closes cleanly, offered back when it opens. Kept in this
computer's garden settings (with the list of your gardens), not in a garden: a garden folder can be shared or synced
between computers whose screens differ (Q1: @hesco, in chat, 2026-12-21 15:52). Restoring is always offered, never done
by itself. The last size and place can be named (desk-home, desk-office, laptop), and any named one chosen when the
window opens (@hesco, in chat, 2026-12-21 16:53)."""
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
    """What the window can offer to restore: the last recorded size and place, and the named profiles (desk-home,
    laptop, ...), each saying whether its screen is connected now (None when the window hasn't said which screens are).
    {"recorded": None, "profiles": []} when nothing has been recorded or named."""
    settings = gardens.user_settings()
    screens = settings.get("screens")

    def connected(geometry):
        return None if screens is None else (geometry.get("screen") or "") in screens

    recorded = settings.get("window")
    profiles = [dict(geometry, name=name[len(PROFILE_PREFIX):], screen_connected=connected(geometry))
                for name, geometry in sorted(settings.items())
                if name.startswith(PROFILE_PREFIX) and isinstance(geometry, dict)]
    return {"recorded": recorded, "screen_connected": connected(recorded) if recorded else None,
            "profiles": profiles}


# Each named profile is a table of its own in this computer's settings: ["window profile: desk-home"] (#483).
PROFILE_PREFIX = "window profile: "


def name_profile(name):
    """Keep the last recorded size and place under a name, such as desk-home or laptop (@hesco, in chat, 2026-12-21
    16:53), to choose again whenever the window opens. A name already used is updated."""
    name = (name or "").strip()
    if not name:
        raise GardenError("give the window profile a name, such as desk-home or laptop")

    settings = gardens.user_settings()
    recorded = settings.get("window")
    if not recorded:
        raise GardenError("there's no window size and place to name yet: one is recorded when the window closes")

    settings[PROFILE_PREFIX + name] = {key: recorded[key] for key in NUMBERS + ("maximized", "screen")}
    gardens.save_user_settings(settings)
    return dict(settings[PROFILE_PREFIX + name], name=name)


def forget_profile(name):
    """Remove a named profile."""
    settings = gardens.user_settings()
    if settings.pop(PROFILE_PREFIX + (name or ""), None) is None:
        raise GardenError("no window profile called %r" % name)
    gardens.save_user_settings(settings)
    return {"forgotten": name}
