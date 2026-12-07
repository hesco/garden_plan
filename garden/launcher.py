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
    "packaged": "installed by a package manager, already on PATH",
}
PACKAGE_BIN_FOLDERS = ("/usr/bin", "/bin", "/app/bin", "/snap/bin")    # Debian/RPM packages, Flatpak, Snap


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
    folder = os.path.realpath(os.path.dirname(link))
    return dirs.index(folder) if folder in dirs else len(dirs)


def choose_link(program_command=None, system_link=SYSTEM_LINK, user=None, env_path=None):
    """Where the link belongs: a link that already works (the first on PATH); else the system location when its folder
    is writable (running as root, or a user-owned /usr/local); else ~/.local/bin. A broken or foreign link in a
    place you cannot write is never chosen: stale() reports it."""
    program_command = program_command or command()
    user = user or user_link()
    cands = sorted([system_link, user], key=lambda l: _path_rank(l, env_path))
    for link in cands:
        if state(link, program_command, "linux") == "ok":
            return link
    if os.access(os.path.dirname(system_link), os.W_OK):
        return system_link
    return user


def stale(chosen, program_command=None, system_link=SYSTEM_LINK, user=None):
    """[(path, state)] for the other places a `garden` command could be that are broken or point elsewhere."""
    program_command = program_command or command()
    out = []
    for link in (system_link, user or user_link()):
        if link != chosen:
            link_state = state(link, program_command, "linux")
            if link_state in ("wrong", "dangling", "not-a-link"):
                out.append((link, link_state))
    return out


def on_path_command(env_path=None):
    """The `garden` a new shell would run (shutil.which), or None."""
    return shutil.which("garden", path=env_path)


def remove_hint(link):
    """The command that removes a stale link (with sudo when its folder is not writable)."""
    sudo = "" if os.access(os.path.dirname(link), os.W_OK) or not shutil.which("sudo") else "sudo "
    return "%srm %s" % (sudo, link)


def survey(program_command=None, env_path=None, system_link=SYSTEM_LINK, user=None, osname=None):
    """Everything init and doctor report about the command, as data:
    {command, link, state, stale: [(path, state)], which, which_ok}."""
    program_command = program_command or command(osname=osname)
    if (osname or paths.system()) == "windows":
        found_on_path = on_path_command(env_path)
        runs_this_program = bool(found_on_path) and (os.path.normcase(os.path.realpath(found_on_path))
                                                     == os.path.normcase(os.path.realpath(program_command)))
        return {"command": program_command, "link": None, "state": "windows", "stale": [], "which": found_on_path,
                "which_ok": runs_this_program}
    if is_package_managed(program_command):
        found_on_path = on_path_command(env_path)
        return {"command": program_command, "link": None, "state": "packaged", "stale": [], "which": found_on_path,
                "which_ok": bool(found_on_path) and os.path.realpath(found_on_path) == os.path.realpath(program_command)}
    link = choose_link(program_command, system_link, user, env_path)
    found_on_path = on_path_command(env_path)
    return {"command": program_command, "link": link, "state": state(link, program_command, "linux"),
            "stale": stale(link, program_command, system_link, user), "which": found_on_path,
            "which_ok": bool(found_on_path) and os.path.realpath(found_on_path) == os.path.realpath(program_command)}


def is_package_managed(program_command):
    """True when a package manager put the command in a system folder: no link to make, nothing to repair."""
    return os.path.dirname(os.path.abspath(program_command)) in PACKAGE_BIN_FOLDERS


def on_path(folder, env_path=None):
    want = os.path.realpath(folder)
    return any(os.path.realpath(p) == want for p in (env_path if env_path is not None
                                                      else os.environ.get("PATH", "")).split(os.pathsep) if p)


def state(link, program_command, osname=None):
    """One of STATES for `link` against the program's entry point `program_command`."""
    if (osname or paths.system()) == "windows":
        return "windows"
    if not os.path.lexists(link):
        return "missing"
    if not os.path.islink(link):
        return "ok" if os.path.realpath(link) == os.path.realpath(program_command) else "not-a-link"
    if not os.path.exists(link):
        return "dangling"
    return "ok" if os.path.realpath(link) == os.path.realpath(program_command) else "wrong"


def describe(link, program_command, osname=None):
    link_state = state(link, program_command, osname)
    if link_state == "wrong":
        return "%s: %s (%s), not %s" % (link, STATES[link_state], os.path.realpath(link), program_command)
    if link_state == "windows":
        return "%s (%s)" % (STATES[link_state], os.path.dirname(program_command))
    return "%s: %s" % (link, STATES[link_state])


def fix(link, program_command, osname=None):
    """Create the link, or replace a wrong or dangling one. Returns the state it found. Never replaces a real file.
    GardenError (with the command to run by hand) when it cannot."""
    link_state = state(link, program_command, osname)
    if link_state in ("ok", "windows"):
        return link_state
    if link_state == "not-a-link":
        raise GardenError("%s is a file, not a link; move it away, then run this again" % link)
    if not os.path.exists(program_command):
        raise GardenError("the program's command %s does not exist (is garden installed in this venv?)" % program_command)
    try:
        os.makedirs(os.path.dirname(link), exist_ok=True)
        temporary_link = link + ".garden-new"
        if os.path.lexists(temporary_link):
            os.remove(temporary_link)
        os.symlink(program_command, temporary_link)
        os.replace(temporary_link, link)                     # atomic: a wrong link is never left missing
    except PermissionError:
        sudo = "sudo " if shutil.which("sudo") else ""
        raise GardenError("no permission to write %s; run: %sln -sfn %s %s" % (link, sudo, program_command, link))
    return link_state


def findings(info):
    """[(level, text, how to fix or None)] for a survey(): level is "ok" or "warn". Used by init and doctor."""
    out = []
    program_command, link, link_state = info["command"], info["link"], info["state"]
    if link_state in ("windows", "packaged"):
        out.append(("ok", "%s (%s)" % (STATES[link_state], os.path.dirname(program_command)), None))
    elif link_state == "ok":
        out.append(("ok", "%s %s" % (link, STATES[link_state]), None))
    elif link_state == "not-a-link":
        out.append(("warn", describe(link, program_command), "move that file away, then: garden doctor --fix-link"))
    else:
        out.append(("warn", describe(link, program_command), "garden doctor --fix-link (or: ln -sfn %s %s)" % (program_command, link)))
    for path, _ in info["stale"]:
        out.append(("warn", describe(path, program_command), remove_hint(path)))
    if link_state not in ("windows", "packaged") and link and not on_path(os.path.dirname(link)):
        d = os.path.dirname(link)
        out.append(("warn", "%s is not on your PATH" % d,
                    "open a new login shell (Debian's ~/.profile adds ~/.local/bin once it exists)"
                    if d == os.path.dirname(user_link()) else "add %s to PATH in ~/.profile" % d))
    if not info["which"]:
        out.append(("warn", "no `garden` on your PATH", None))
    elif not info["which_ok"]:
        out.append(("warn", "`garden` on your PATH is %s, not this program (%s)" % (info["which"], program_command),
                    "fix or remove that one; if your shell still runs an old path, `hash -r`"))
    return out


def needs_repair(info):
    """True when the survey found a link that garden can make or mend (missing, wrong, dangling)."""
    return info["state"] not in ("ok", "windows", "not-a-link", "packaged")


def repair(info, dry_run=False):
    """Make or mend the link a survey() found missing or wrong. No prompts: the caller has decided.

    Returns {"action", "link", "command", "error", "link_folder_on_path", "survey"}; action is "nothing" (nothing to
    do), "would link" (dry run), "linked" or "failed" (error says why and what to run by hand); survey is the state
    after the repair."""
    result = {"action": "nothing", "link": info["link"], "command": info["command"], "error": None,
              "link_folder_on_path": None, "survey": info}
    if not needs_repair(info):
        return result

    if dry_run:
        result["action"] = "would link"
        return result

    try:
        fix(info["link"], info["command"])
    except GardenError as error:
        result["action"] = "failed"
        result["error"] = str(error)
        return result

    result["action"] = "linked"
    result["link_folder_on_path"] = on_path(os.path.dirname(info["link"]))
    result["survey"] = survey(info["command"])
    return result

