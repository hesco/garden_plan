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
import sys
import re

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


PROMPT_LINES = [
    # The garden a command run here would use, in the prompt, as a venv's is: (garden:backyard). Worked out again at
    # every prompt, so it follows `cd`: the garden folder you're in, else the one open in this shell (the same order
    # as paths.resolve; --data-dir and GARDEN_HOME aren't shown). GARDEN_PROMPT=no leaves the prompt alone.
    r"""__garden_prompt() {
    [ "$GARDEN_PROMPT" = no ] && return
    local dir="$PWD"
    while :; do
        if [ -f "$dir/garden.toml" ]; then printf '(garden:%s) ' "${dir##*/}"; return; fi
        [ -z "$dir" ] || [ "$dir" = / ] && break
        dir="${dir%/*}"
    done
    [ -n "$GARDEN_OPEN_NAME" ] && printf '(garden:%s) ' "$GARDEN_OPEN_NAME"
}""",
    "[ -n \"$ZSH_VERSION\" ] && setopt PROMPT_SUBST",
    "case \"$PS1\" in *__garden_prompt*) ;; *) PS1='$(__garden_prompt)'\"$PS1\" ;; esac",
]


def open_commands(name, shell="bash"):
    """The shell lines that open a garden in this shell: GARDEN_OPEN, GARDEN_OPEN_NAME, and the prompt (so the
    prompt shows it whether the lines come through shell-init's function or an `eval` by hand)."""
    garden = find(name)
    if not garden["exists"]:
        raise GardenError("%s is in your list, but its folder has no garden.toml: %s. Next: `garden gardens forget "
                          "%s`, or put it back." % (garden["name"], garden["folder"], garden["name"]))
    return [
        "export %s=%s" % (OPEN_VARIABLE, shell_quote(garden["folder"])),
        "export %s=%s" % (OPEN_NAME_VARIABLE, shell_quote(garden["name"])),
    ] + PROMPT_LINES


def close_commands():
    return ["unset %s %s" % (OPEN_VARIABLE, OPEN_NAME_VARIABLE)]


def shell_quote(text):
    return "'" + text.replace("'", "'\"'\"'") + "'"


def command_name():
    """The name this garden was run by: `garden`, or `garden-plan` where another program owns `garden` (#220, #224).
    The shell function and the hints use the same name, so they never stand in for someone else's `garden`."""
    invoked = os.path.basename(sys.argv[0] or "")
    return "garden-plan" if invoked.startswith("garden-plan") else "garden"


def shell_function(name=None):
    """What `garden gardens shell-init` prints: the function, named for the command (`garden` or `garden-plan`),
    and the prompt's setup."""
    name = name or command_name()
    return SHELL_FUNCTION.replace("__GARDEN__", name) + "\n".join(PROMPT_LINES) + "\n"


def function_missing_advice(name, rc_files=(".bashrc", ".zshrc")):
    """What to say when `garden gardens open` runs in a shell without the function: the next step, depending on
    whether a startup file already has it (then this shell started before it was added)."""
    command = command_name()
    by_hand = 'eval "$(%s gardens open %s --shell)"' % (command, name)
    has_it = [rc for rc in rc_files if rc_has_line(os.path.join(paths.home(), rc))]
    if has_it:
        return ("Your ~/%s sets up `%s gardens open`, but this shell started before it was added. Run:\n"
                "  source ~/%s\n"
                "(or open a new terminal), then `%s gardens open %s` again. Or, in this shell only:\n  %s"
                % (has_it[0], command, has_it[0], command, name, by_hand))
    return ("To open it in this shell, run:\n  %s\n"
            "Or once, so `%s gardens open %s` does it and shows it in the prompt:\n"
            '  eval "$(%s gardens shell-init --install)"\n'
            "(adds a line to your ~/.bashrc, asking first, and loads it into this shell)." % (by_hand, command, name, command))


def rc_line(name=None):
    return 'eval "$(%s gardens shell-init)"' % (name or command_name())


RC_LINE = rc_line("garden")
RC_PATTERN = re.compile(r"\bgarden(-plan)? gardens shell-init\b")


def rc_file(shell=None):
    """The startup file for the user's shell: ~/.zshrc for zsh, else ~/.bashrc."""
    shell = shell or os.environ.get("SHELL", "")
    return os.path.join(paths.home(), ".zshrc" if os.path.basename(shell) == "zsh" else ".bashrc")


def rc_has_line(path=None):
    return bool(RC_PATTERN.search(read_text(path or rc_file())))


def install_rc_line(path=None):
    """Add the shell-init line to the startup file, once. Returns (path, added: False when it was already there)."""
    path = path or rc_file()
    if rc_has_line(path):
        return path, False
    existing = read_text(path)
    with open(path, "a", encoding="utf-8") as rc:
        if existing and not existing.endswith("\n"):
            rc.write("\n")
        rc.write("# garden: `%s gardens open NAME` opens a garden in this shell, and the prompt names it (#211)\n"
                 % command_name())
        rc.write(rc_line() + "\n")
    return path, True


def read_text(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as text:
            return text.read()
    except OSError:
        return ""


SHELL_FUNCTION = r'''# garden: open a garden in this shell (#211). Added by: eval "$(__GARDEN__ gardens shell-init)"
__GARDEN__() {
    local word passthrough=
    for word in "$@"; do                  # --shell, --default and --help print text, not shell lines: run as they are
        case "$word" in --shell|--default|-h|--help) passthrough=1 ;; esac
    done
    if [ -z "$passthrough" ] && [ "$1" = gardens ] && { { [ "$2" = open ] && [ -n "$3" ]; } || [ "$2" = close ]; }; then
        local lines
        lines=$(command __GARDEN__ gardens "$2" "${@:3}" --shell) || return
        eval "$lines"
        if [ "$2" = open ]; then echo "open in this shell: $GARDEN_OPEN_NAME ($GARDEN_OPEN)"; else echo "closed"; fi
    else
        command __GARDEN__ "$@"
    fi
}
export GARDEN_SHELL_FUNCTION=1     # so `garden gardens open` knows this shell has the function
'''
