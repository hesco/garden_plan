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


def _path_dirs(env_path=None):
    return [os.path.realpath(p) for p in (env_path if env_path is not None else os.environ.get("PATH", "")).split(
        os.pathsep) if p]


def _path_rank(link, env_path=None):
    dirs = _path_dirs(env_path)
    d = os.path.realpath(os.path.dirname(link))
    return dirs.index(d) if d in dirs else len(dirs)


def choose_link(cmd=None, system_link=SYSTEM_LINK, user=None, env_path=None):
    """Where the link belongs: a link that already works (the first on PATH); else the system location when its folder
    is writable (running as root, or a user-owned /usr/local); else ~/.local/bin. A broken or foreign link in a
    place you cannot write is never chosen: stale() reports it."""
    cmd = cmd or command()
    user = user or user_link()
    cands = sorted([system_link, user], key=lambda l: _path_rank(l, env_path))
    for link in cands:
        if state(link, cmd, "linux") == "ok":
            return link
    if os.access(os.path.dirname(system_link), os.W_OK):
        return system_link
    return user


def stale(chosen, cmd=None, system_link=SYSTEM_LINK, user=None):
    """[(path, state)] for the other places a `garden` command could be that are broken or point elsewhere."""
    cmd = cmd or command()
    out = []
    for link in (system_link, user or user_link()):
        if link != chosen:
            st = state(link, cmd, "linux")
            if st in ("wrong", "dangling", "not-a-link"):
                out.append((link, st))
    return out


def on_path_command(env_path=None):
    """The `garden` a new shell would run (shutil.which), or None."""
    return shutil.which("garden", path=env_path)


def remove_hint(link):
    """The command that removes a stale link (with sudo when its folder is not writable)."""
    sudo = "" if os.access(os.path.dirname(link), os.W_OK) or not shutil.which("sudo") else "sudo "
    return "%srm %s" % (sudo, link)


def survey(cmd=None, env_path=None, system_link=SYSTEM_LINK, user=None, osname=None):
    """Everything init and doctor report about the command, as data:
    {command, link, state, stale: [(path, state)], which, which_ok}."""
    cmd = cmd or command(osname=osname)
    if (osname or paths.system()) == "windows":
        w = on_path_command(env_path)
        return {"command": cmd, "link": None, "state": "windows", "stale": [], "which": w,
                "which_ok": bool(w) and os.path.normcase(os.path.realpath(w)) == os.path.normcase(os.path.realpath(cmd))}
    link = choose_link(cmd, system_link, user, env_path)
    w = on_path_command(env_path)
    return {"command": cmd, "link": link, "state": state(link, cmd, "linux"),
            "stale": stale(link, cmd, system_link, user), "which": w,
            "which_ok": bool(w) and os.path.realpath(w) == os.path.realpath(cmd)}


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


def findings(info):
    """[(level, text, how to fix or None)] for a survey(): level is "ok" or "warn". Used by init and doctor."""
    out = []
    cmd, link, st = info["command"], info["link"], info["state"]
    if st == "windows":
        out.append(("ok", "%s (%s)" % (STATES[st], os.path.dirname(cmd)), None))
    elif st == "ok":
        out.append(("ok", "%s %s" % (link, STATES[st]), None))
    elif st == "not-a-link":
        out.append(("warn", describe(link, cmd), "move that file away, then: garden doctor --fix-link"))
    else:
        out.append(("warn", describe(link, cmd), "garden doctor --fix-link (or: ln -sfn %s %s)" % (cmd, link)))
    for path, s in info["stale"]:
        out.append(("warn", describe(path, cmd), remove_hint(path)))
    if st != "windows" and link and not on_path(os.path.dirname(link)):
        d = os.path.dirname(link)
        out.append(("warn", "%s is not on your PATH" % d,
                    "open a new login shell (Debian's ~/.profile adds ~/.local/bin once it exists)"
                    if d == os.path.dirname(user_link()) else "add %s to PATH in ~/.profile" % d))
    if not info["which"]:
        out.append(("warn", "no `garden` on your PATH", None))
    elif not info["which_ok"]:
        out.append(("warn", "`garden` on your PATH is %s, not this program (%s)" % (info["which"], cmd),
                    "fix or remove that one; if your shell still runs an old path, `hash -r`"))
    return out
