"""The `garden` command on PATH: a link to the installed program's entry point (#36).

No prompts here (CLAUDE.md, #25): `garden init`, `garden doctor` and a future installer (#23) call these and decide
what to ask. Linux and macOS use a symbolic link; Windows has none (the Scripts folder goes on PATH instead)."""
import os, shutil, sys
from . import paths
from .db import GardenError

SYSTEM_LINK = "/usr/local/bin/garden"
STATES = {
    "ok": "links to this program",
    "missing": "no command there",
    "wrong": "a link to another garden program",
    "dangling": "a link to something that no longer exists",
    "not-a-link": "a file that is not a link (left alone)",
    "windows": "Windows: add the program's Scripts folder to PATH",
}


def command(prefix=None, osname=None):
    """The entry point of the running install: <venv>/bin/garden (Scripts\\garden.exe on Windows)."""
    prefix = prefix or sys.prefix
    if (osname or paths.system()) == "windows":
        return os.path.join(prefix, "Scripts", "garden.exe")
    return os.path.join(prefix, "bin", "garden")


def user_link():
    return os.path.join(paths.home(), ".local", "bin", "garden")


def choose_link(system_link=SYSTEM_LINK, user=None):
    """Where the link belongs: the system one if it exists already or its folder is writable, else ~/.local/bin."""
    if os.path.lexists(system_link) or os.access(os.path.dirname(system_link), os.W_OK):
        return system_link
    return user or user_link()


def on_path(folder, env_path=None):
    want = os.path.realpath(folder)
    return any(os.path.realpath(p) == want for p in (env_path if env_path is not None
                                                      else os.environ.get("PATH", "")).split(os.pathsep) if p)


def state(link, cmd, osname=None):
    """One of STATES for `link` against the program's entry point `cmd`."""
    if (osname or paths.system()) == "windows":
        return "windows"
    if not os.path.lexists(link):
        return "missing"
    if not os.path.islink(link):
        return "ok" if os.path.realpath(link) == os.path.realpath(cmd) else "not-a-link"
    if not os.path.exists(link):
        return "dangling"
    return "ok" if os.path.realpath(link) == os.path.realpath(cmd) else "wrong"


def describe(link, cmd, osname=None):
    s = state(link, cmd, osname)
    if s == "wrong":
        return "%s: %s (%s), not %s" % (link, STATES[s], os.path.realpath(link), cmd)
    if s == "windows":
        return "%s (%s)" % (STATES[s], os.path.dirname(cmd))
    return "%s: %s" % (link, STATES[s])


def fix(link, cmd, osname=None):
    """Create the link, or replace a wrong or dangling one. Returns the state it found. Never replaces a real file.
    GardenError (with the command to run by hand) when it cannot."""
    s = state(link, cmd, osname)
    if s in ("ok", "windows"):
        return s
    if s == "not-a-link":
        raise GardenError("%s is a file, not a link; move it away, then run this again" % link)
    if not os.path.exists(cmd):
        raise GardenError("the program's command %s does not exist (is garden installed in this venv?)" % cmd)
    try:
        os.makedirs(os.path.dirname(link), exist_ok=True)
        tmp = link + ".garden-new"
        if os.path.lexists(tmp):
            os.remove(tmp)
        os.symlink(cmd, tmp)
        os.replace(tmp, link)                     # atomic: a wrong link is never left missing
    except PermissionError:
        sudo = "sudo " if shutil.which("sudo") else ""
        raise GardenError("no permission to write %s; run: %sln -sfn %s %s" % (link, sudo, cmd, link))
    return s
