"""Your gardens (#211): the list of them, which one is open in this shell, and which is the default.

A grower may plan several gardens (the backyard, Mom's yard, a community garden plot). Each is a folder of its own,
usually in Documents/garden_plans/NAME, where NAME is the URL-safe form of the garden's name (paths.garden_slug).
This module keeps the list and answers which garden is used; the `garden gardens …` commands print what it returns.

Where things are kept:
- **The list** is the `[gardens]` table of the per-user config file (~/.config/garden/config.toml): NAME = folder.
- **The default** is `[default] workspace` in the same file: the garden used when nothing else says which.
- **The open garden** belongs to one shell: GARDEN_OPEN holds its folder, and GARDEN_OPEN_NAME its name for the
  prompt. A program can't change its parent shell's environment, so `garden gardens shell-init` prints a small shell
  function that runs `garden gardens open NAME --shell` and evaluates what it prints (as pyenv and direnv do).

Which garden a command uses (paths.resolve): --data-dir, GARDEN_HOME, the garden folder you're in, the garden open in
this shell, the default. So inside another garden's folder, that garden is used: opening one never gets in the way.
On the hosted service (#103) the same list comes from the account, and the open garden from the session.
"""
import os

from . import config, paths
from .db import GardenError

OPEN_VARIABLE = "GARDEN_OPEN"                # the open garden's folder, in this shell
OPEN_NAME_VARIABLE = "GARDEN_OPEN_NAME"      # and its name, for the prompt


# ------------------------------------------------------------------ the per-user file
def user_settings():
    """The per-user config file's contents ({} when it isn't written yet, or can't be read)."""
    path = paths.user_config_file()
    try:
        return config.read(path) if os.path.exists(path) else {}
    except (OSError, ValueError):
        return {}


def save_user_settings(settings):
    config.write(paths.user_config_file(), settings)


def listed():
    """{name: folder} of the gardens in the list, in the order they were added."""
    return dict(user_settings().get("gardens", {}))


def default_folder():
    folder = user_settings().get("default", {}).get("workspace")
    return os.path.abspath(folder) if folder else None


def open_folder():
    folder = os.environ.get(OPEN_VARIABLE)
    return os.path.abspath(folder) if folder else None


# ------------------------------------------------------------------ one garden
def display_name(folder):
    """A garden's name as written in its garden.toml (garden.name), else its folder's name."""
    try:
        settings = config.read(os.path.join(folder, paths.CONFIG_NAME))
    except (OSError, ValueError):
        return os.path.basename(folder)
    return config.get(settings, "garden.name") or os.path.basename(folder)


def describe(name, folder):
    """{name, display_name, folder, exists, zone, open, default}: one garden, for `list` and the API."""
    toml = os.path.join(folder, paths.CONFIG_NAME)
    exists = os.path.isfile(toml)
    zone = None
    if exists:
        try:
            zone = config.get(config.read(toml), "site.zone")
        except (OSError, ValueError):
            zone = None
    return {"name": name, "display_name": display_name(folder) if exists else name, "folder": folder,
            "exists": exists, "zone": zone, "open": folder == open_folder(), "default": folder == default_folder()}


def all_gardens():
    """Every garden in the list, plus the default and the open one when they aren't in it: [describe(...)]."""
    gardens = listed()
    folders = {os.path.abspath(folder) for folder in gardens.values()}
    for extra in (default_folder(), open_folder()):
        if extra and extra not in folders:
            gardens[paths.garden_slug(os.path.basename(extra))] = extra
            folders.add(extra)
    return [describe(name, os.path.abspath(folder)) for name, folder in gardens.items()]


def find(name):
    """The folder of the garden called name (its list name, or its display name). GardenError when there's none."""
    gardens = {garden["name"]: garden for garden in all_gardens()}
    slug = paths.garden_slug(name)
    if name in gardens or slug in gardens:
        return gardens.get(name) or gardens[slug]
    names = ", ".join(sorted(gardens)) or "none yet"
    raise GardenError("no garden called %r. Your gardens: %s. Next: `garden gardens init %s` makes it, or "
                      "`garden gardens add FOLDER` lists a garden you already have." % (name, names, name))


# ------------------------------------------------------------------ changing the list
def add(folder, name=None):
    """Put a garden folder in the list, under name (default: its display name's URL-safe form). Returns the name."""
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isfile(os.path.join(folder, paths.CONFIG_NAME)):
        raise GardenError("%s isn't a garden (no %s). Next: `garden gardens init %s` makes one there."
                          % (folder, paths.CONFIG_NAME, folder))
    name = paths.garden_slug(name or display_name(folder))
    settings = user_settings()
    gardens = settings.setdefault("gardens", {})
    taken = gardens.get(name)
    if taken and os.path.abspath(taken) != folder:
        raise GardenError("the name %r is already %s. Next: give another with --name." % (name, taken))
    gardens[name] = folder
    save_user_settings(settings)
    return name


def forget(name):
    """Take a garden out of the list (its folder and plan are untouched). Returns its folder."""
    garden = find(name)
    settings = user_settings()
    gardens = settings.get("gardens", {})
    for listed_name, folder in list(gardens.items()):
        if os.path.abspath(folder) == garden["folder"]:
            del gardens[listed_name]
    if settings.get("default", {}).get("workspace") and default_folder() == garden["folder"]:
        del settings["default"]["workspace"]
    save_user_settings(settings)
    return garden["folder"]


def make_default(name):
    """Make a garden the default: the one used when nothing else says which. Returns its folder."""
    garden = find(name)
    settings = user_settings()
    settings.setdefault("default", {})["workspace"] = garden["folder"]
    save_user_settings(settings)
    return garden["folder"]


def rename(name, new_display_name):
    """Change a garden's name as written (garden.name in its garden.toml), and its name in the list. The folder
    stays where it is. Returns the new list name."""
    garden = find(name)
    toml = os.path.join(garden["folder"], paths.CONFIG_NAME)
    settings = config.read(toml)
    config.set_(settings, "garden.name", new_display_name)
    config.write(toml, settings)
    new_name = paths.garden_slug(new_display_name)
    user = user_settings()
    gardens = user.get("gardens", {})
    for listed_name, folder in list(gardens.items()):
        if os.path.abspath(folder) == garden["folder"]:
            del gardens[listed_name]
    gardens[new_name] = garden["folder"]
    user["gardens"] = gardens
    save_user_settings(user)
    return new_name


# ------------------------------------------------------------------ which garden, and opening one in a shell
def which(data_dir_arg=None):
    """{folder, data, name, display_name, chosen_by}: the garden a command run here would use, and why."""
    data, workspace, how = paths.resolve(data_dir_arg)
    folder = workspace or os.path.dirname(data)
    name = next((garden["name"] for garden in all_gardens() if garden["folder"] == folder), None)
    return {"folder": workspace, "data": data, "name": name,
            "display_name": display_name(workspace) if workspace else None, "chosen_by": how}


def open_commands(name, shell="bash"):
    """The shell lines that open a garden in this shell: GARDEN_OPEN, GARDEN_OPEN_NAME, and the prompt."""
    garden = find(name)
    if not garden["exists"]:
        raise GardenError("%s is in your list, but its folder has no garden.toml: %s. Next: `garden gardens forget "
                          "%s`, or put it back." % (garden["name"], garden["folder"], garden["name"]))
    return [
        "export %s=%s" % (OPEN_VARIABLE, shell_quote(garden["folder"])),
        "export %s=%s" % (OPEN_NAME_VARIABLE, shell_quote(garden["name"])),
    ]


def close_commands():
    return ["unset %s %s" % (OPEN_VARIABLE, OPEN_NAME_VARIABLE)]


def shell_quote(text):
    return "'" + text.replace("'", "'\"'\"'") + "'"


SHELL_FUNCTION = r'''# garden: open a garden in this shell (#211). Added by: eval "$(garden gardens shell-init)"
garden() {
    if [ "$1" = gardens ] && { { [ "$2" = open ] && [ -n "$3" ]; } || [ "$2" = close ]; }; then
        local lines
        lines=$(command garden gardens "$2" "${@:3}" --shell) || return
        eval "$lines"
        if [ "$2" = open ]; then echo "open in this shell: $GARDEN_OPEN_NAME ($GARDEN_OPEN)"; else echo "closed"; fi
    else
        command garden "$@"
    fi
}
# The open garden in the prompt, as a venv's is: (garden:backyard). GARDEN_PROMPT=no leaves the prompt alone.
__garden_prompt() { [ -n "$GARDEN_OPEN_NAME" ] && [ "$GARDEN_PROMPT" != no ] && printf '(garden:%s) ' "$GARDEN_OPEN_NAME"; }
[ -n "$ZSH_VERSION" ] && setopt PROMPT_SUBST
case "$PS1" in *__garden_prompt*) ;; *) PS1='$(__garden_prompt)'"$PS1" ;; esac
'''
