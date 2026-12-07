"""Where things live, per platform, resolved in one place (#30, #23).

Two roots:
  code       this garden program: the `garden` package, scripts/, and the shipped reference data (code/data/).
  workspace  one garden: garden.toml at its top, its data folder (default WORKSPACE/data, the same layout as the repo's
             data/: crops, seeds, templates, manifest.json, and local/ with the plan, the database, out/, backups).

The data folder a command uses is, in order:
  1. --data-dir DIR
  2. $GARDEN_HOME
  3. the nearest garden.toml at or above the current folder  -> its [paths] data (default "data")
  4. ./data, when it exists (a checkout of this repository works as before)
  5. the default workspace remembered in the user config file (written by `garden init`)
  6. ./data (it does not exist: commands then say to run `garden init`)

Nothing here creates anything; `recommend()` only proposes locations for `garden init` and `garden config paths`."""
import os, platform, sys

APP = "garden"
CONFIG_NAME = "garden.toml"           # at the top of a workspace
USER_CONFIG_NAME = "config.toml"      # in the per-user config folder: remembers the default workspace
WORKSPACE_NAME = "garden_plan"


def system():
    """'linux', 'macos', 'windows' or another lower-case platform name."""
    s = platform.system().lower()
    return {"darwin": "macos"}.get(s, s or sys.platform)


def home():
    return os.path.expanduser("~")


def code_root():
    """The folder holding the garden package (a checkout, or an install)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def shipped_data():
    """Reference data shipped with the program (crops, seeds, templates, zones): data/ in a checkout, or the copy an
    installed package carries as garden/_data (#44)."""
    return _checkout_or_package("data", "_data", "manifest.json")


def legacy_scripts():
    """The legacy report scripts (scripts/ in a checkout, garden/_scripts in an installed package)."""
    return _checkout_or_package("scripts", "_scripts", "build_report.py")


def _checkout_or_package(checkout_folder, package_folder, marker):
    in_checkout = os.path.join(code_root(), checkout_folder)
    if os.path.exists(os.path.join(in_checkout, marker)):
        return in_checkout
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), package_folder)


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
        "workspace": (os.path.join(documents_dir(osname), WORKSPACE_NAME), "your garden: garden.toml, data/, your plan"),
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

    Order: --data-dir, $GARDEN_HOME, the nearest garden.toml at or above `cwd`, the default garden remembered in the
    user config file. A bare ./data is not a garden: in the program's own folder it is the program's data (templates,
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
