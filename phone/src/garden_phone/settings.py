"""The phone's own settings (#390, #393): kept as a small JSON file in the app's data folder, so they survive an
update of the app. Plain functions, no interface."""
import json
import os

from garden_phone import discovery

FILE_NAME = "settings.json"
DEFAULTS = {
    "sync_port": discovery.DEFAULT_PORT,
    "desktop": "",
}


def path_in(app_data):
    return os.path.join(str(app_data), FILE_NAME)


def load(app_data):
    """The settings, with a default for anything never set or unreadable."""
    values = dict(DEFAULTS)
    try:
        with open(path_in(app_data), encoding="utf-8") as settings_file:
            stored = json.load(settings_file)
    except (OSError, ValueError):
        return values

    if isinstance(stored, dict):
        values.update({name: value for name, value in stored.items() if name in DEFAULTS})
    return values


def save(app_data, **changes):
    """Change some settings, keep the rest; returns them all."""
    values = load(app_data)
    values.update({name: value for name, value in changes.items() if name in DEFAULTS})

    os.makedirs(str(app_data), exist_ok=True)
    with open(path_in(app_data), "w", encoding="utf-8") as settings_file:
        json.dump(values, settings_file, indent=2)
    return values


def valid_port(value):
    """A port number a desktop could listen on, or None."""
    try:
        port = int(value)
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None
