"""Where things live, per platform, resolved in one place (#30, #23).

Two roots:
  code       this garden program: the `garden` package and the shipped reference data (code/data/).
  workspace  one garden: garden.toml at its top, its data folder (default WORKSPACE/data, the same layout as the repo's
             data/: crops, seeds, templates, manifest.json, and local/ with the plan, the database, out/, backups).

The data folder a command uses is, in order (resolve(); first match wins):
  1. --data-dir DIR
  2. $GARDEN_HOME
  3. the nearest garden.toml at or above the current folder  -> its [paths] data (default "data")
  4. the garden open in this shell: $GARDEN_OPEN, set by `garden gardens open NAME` (#211)
  5. the default garden remembered in the user config file (`garden init`, `garden gardens open NAME --default`)
  6. ./data, with a note that no garden was found (#209 decides what should happen here)

Nothing here creates anything; `recommend()` only proposes locations for `garden init` and `garden config paths`."""
import os, platform, sys

APP = "garden"
CONFIG_NAME = "garden.toml"           # at the top of a workspace
USER_CONFIG_NAME = "config.toml"      # in the per-user config folder: remembers the default workspace
GARDENS_NAME = "garden_plans"        # in the Documents folder: one folder per garden (#211)
DEFAULT_GARDEN_NAME = "My garden"     # what `garden init` calls a garden you don't name


def garden_slug(name):
    """The folder (and URL) name for a garden's display name: lowercase letters, digits, `_` and `-`; spaces and
    anything else become `_` (the maintainer, 2026-12-11, #211 Q1). "Mom's yard" -> "moms_yard"."""
    import re
    import unicodedata
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii").lower()
    plain = re.sub(r"['\u2019`]", "", plain)
    slug = re.sub(r"[^a-z0-9_-]+", "_", plain).strip("_-")
    return re.sub(r"_+", "_", slug) or "garden"


def is_garden_name(argument):
    """A bare name (`backyard`, "Mom's yard"), not a path: no folder separator, not ~, ., or .. ."""
    return bool(argument) and not any(mark in argument for mark in ("/", os.sep, "~")) \
        and argument not in (".", "..")


def system():
    """'linux', 'macos', 'windows' or another lower-case platform name."""
    s = platform.system().lower()
    return {"darwin": "macos"}.get(s, s or sys.platform)


def home():
    return os.path.expanduser("~")


def in_desktop_app():
    """True in the desktop app's own Python: frozen by PyInstaller (Windows), or started by the app's launcher, which
    sets GARDEN_DESKTOP_APP. The Health page then checks what the app uses, not a developer's checkout (#533)."""
    return bool(getattr(sys, "frozen", False)) or os.environ.get("GARDEN_DESKTOP_APP") == "1"


def code_root():
    """The folder holding the garden package (a checkout, or an install)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shipped_data():
    """Reference data shipped with the program (crops, seeds, templates)."""
    return os.path.join(code_root(), "data")


def _xdg(var, default):
    v = os.environ.get(var)
    return v if v and os.path.isabs(v) else os.path.join(home(), default)


def documents_dir(osname=None):
    osname = osname or system()
    if osname == "linux":
        # xdg-user-dirs: XDG_DOCUMENTS_DIR="$HOME/Documents" (localised names on non-English desktops)
        f = os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "user-dirs.dirs")
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("XDG_DOCUMENTS_DIR="):
                        v = line.split("=", 1)[1].strip().strip('"').replace("$HOME", home())
                        if v and v != home():
                            return v
        except OSError:
            pass
    if osname == "windows":
        return os.path.join(os.environ.get("USERPROFILE", home()), "Documents")
    return os.path.join(home(), "Documents")


def user_config_dir(osname=None):
    osname = osname or system()
    if osname == "windows":
        return os.path.join(os.environ.get("APPDATA", os.path.join(home(), "AppData", "Roaming")), APP)
    if osname == "macos":
        return os.path.join(home(), "Library", "Application Support", APP)
    return os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), APP)


def user_cache_dir(osname=None):
    """Downloads garden can fetch again (e.g. `garden site build` sources); safe to delete."""
    osname = osname or system()
    if osname == "windows":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.join(home(), "AppData", "Local")), APP, "Cache")
    if osname == "macos":
        return os.path.join(home(), "Library", "Caches", APP)
    return os.path.join(_xdg("XDG_CACHE_HOME", ".cache"), APP)


def user_config_file(osname=None):
    return os.path.join(user_config_dir(osname), USER_CONFIG_NAME)


def gardens_dir(osname=None):
    """Where gardens live, one folder each: Documents/garden_plans (#211)."""
    return os.path.join(documents_dir(osname), GARDENS_NAME)


def recommend(osname=None):
    """Proposed locations for this platform: {name: (path, what it is for)}."""
    osname = osname or system()
    if osname == "windows":
        local = os.environ.get("LOCALAPPDATA", os.path.join(home(), "AppData", "Local"))
        code = (os.path.join(local, "Programs", APP), "the program (per user)")
        launcher = (os.path.join(local, "Programs", APP, "venv", "Scripts", "garden.exe"), "the command (add its folder to PATH)")
    elif osname == "macos":
        code = (os.path.join(home(), "Library", "Application Support", APP, "program"), "the program (per user)")
        launcher = ("/usr/local/bin/garden", "the command: a link to the program's venv/bin/garden (on PATH)")
    else:
        code = ("/usr/local/" + APP, "the program, for all users (or ~/.local/share/garden for just you)")
        launcher = ("/usr/local/bin/garden", "the command: a link to /usr/local/garden/venv/bin/garden (on PATH)")
    return {
        "gardens": (gardens_dir(osname), "your gardens, one folder each (garden init NAME makes one here)"),
        "workspace": (os.path.join(gardens_dir(osname), garden_slug(DEFAULT_GARDEN_NAME)),
                      "a garden: garden.toml, data/, its plan"),
        "code": code,
        "launcher": launcher,
        "user_config": (user_config_file(osname), "remembers your default garden"),
    }


def find_workspace(start=None):
    """The nearest folder at or above `start` holding garden.toml, or None."""
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, CONFIG_NAME)):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def default_workspace():
    """The workspace remembered by `garden init` in the user config file, or None."""
    from . import config
    try:
        w = config.read(user_config_file()).get("default", {}).get("workspace")
    except (OSError, ValueError):
        return None
    return w if w and os.path.isfile(os.path.join(w, CONFIG_NAME)) else None


def workspace_data(ws):
    """The data folder of workspace `ws` ([paths] data in its garden.toml, default "data")."""
    from . import config
    try:
        rel = config.read(os.path.join(ws, CONFIG_NAME)).get("paths", {}).get("data") or "data"
    except (OSError, ValueError):
        rel = "data"
    return os.path.normpath(os.path.join(ws, os.path.expanduser(rel)))


def resolve(arg=None, cwd=None):
    """(data folder, workspace or None, how it was chosen).

    Order: --data-dir, $GARDEN_HOME, the nearest garden.toml at or above `cwd`, the garden open in this shell
    ($GARDEN_OPEN, from `garden gardens open`: #211), the default garden remembered in the user config file. A bare ./data is not a garden: in the program's own folder it is the program's data (templates,
    crops, zones), never a user's. Nothing changes the current directory: the data folder comes back absolute, so a
    GUI or another process can use the same rule."""
    cwd = os.path.abspath(cwd or os.getcwd())
    if arg:
        d = os.path.abspath(arg)
        return d, _ws_of(d), "--data-dir"
    if os.environ.get("GARDEN_HOME"):
        d = os.path.abspath(os.environ["GARDEN_HOME"])
        return d, _ws_of(d), "GARDEN_HOME"
    ws = find_workspace(cwd)
    if ws:
        return workspace_data(ws), ws, "garden.toml in %s" % ws
    opened = os.environ.get("GARDEN_OPEN")               # `garden gardens open NAME`, in this shell (#211)
    if opened and os.path.isfile(os.path.join(opened, CONFIG_NAME)):
        ws = os.path.abspath(opened)
        return workspace_data(ws), ws, "open in this shell (garden gardens open %s)" % (
            os.environ.get("GARDEN_OPEN_NAME") or os.path.basename(ws))
    ws = default_workspace()
    if ws:
        return workspace_data(ws), ws, "default garden (%s)" % user_config_file()
    hint = "none found: run `garden init`, or pass --data-dir"
    if os.path.exists(os.path.join(cwd, "data", "local", "garden.sqlite")):
        hint += " (./data here is not used unless you pass --data-dir data)"
    return os.path.join(cwd, "data"), None, hint


def _ws_of(data):
    """The workspace a data folder belongs to: the folder above it, when that holds garden.toml."""
    up = os.path.dirname(os.path.abspath(data))
    return up if os.path.isfile(os.path.join(up, CONFIG_NAME)) else None


def crop_reference(data):
    """crop_reference.json: the data folder's copy, else the one shipped with the program."""
    for p in (os.path.join(data, "crops", "crop_reference.json"),
              os.path.join(shipped_data(), "crops", "crop_reference.json")):
        if os.path.exists(p):
            return p
    return os.path.join(shipped_data(), "crops", "crop_reference.json")
