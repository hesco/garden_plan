"""The `garden` command on PATH: a link to the installed program's entry point (#36).

No prompts here (.claude/CLAUDE.md, #25): `garden init`, `garden doctor` and a future installer (#23) call these and decide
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


DIFFERENT_GARDEN_PAGE = "docs/app/different_garden_installed.md"

# Other programs called `garden` (#224), recognized by where they install, never by running them: one is a game.
KNOWN_OTHERS = [
    (os.path.join(".garden", "bin"), "Garden.io's DevOps command"),
    (os.path.join(".cargo", "bin"), "probably the Rust garden for git trees (garden-tools)"),
    ("/usr/games", "Debian's game Garden of Coloured Lights"),
    ("homebrew", "a Homebrew garden (Garden.io's or the Rust one)"),
    ("linuxbrew", "a Homebrew garden (Garden.io's or the Rust one)"),
]

# What this program's command looks like inside: pip's entry-point script (`from garden.cli import main`), or a
# wrapper that starts the module (`python -m garden`, as `garden dev try` and the tests do). Code, not a mention of
# the name: a different program's script might say "garden-plan" in a message.
OWN_MARKERS = (b"from garden.cli import", b"-m garden ", b"-m garden\n", b'-m garden"')


def is_this_garden(found, program_command=None):
    """True when `found` is this program or another install of it (another virtualenv, a try): it links to this
    program's command, or it is a small script that starts garden's Python module. Only reads the file, never runs
    it: a different `garden` might be anything."""
    program_command = program_command or command()
    if os.path.realpath(found) == os.path.realpath(program_command):
        return True
    try:
        with open(os.path.realpath(found), "rb") as script:
            start = script.read(4096)
    except OSError:
        return False
    if b"\0" in start:                 # a compiled program: not garden, which is Python
        return False
    return any(marker in start for marker in OWN_MARKERS)


def known_other(found):
    """A name for a different program called garden, from where it lives (#224), or None."""
    where = os.path.realpath(found)
    for folder, name in KNOWN_OTHERS:
        if folder in where or folder in found:
            return name
    return None


def without_program_folder(program_command, env_path=None):
    """PATH as a new terminal sees it: without this virtualenv's own bin folder, which is first only while the venv
    is activated. A new terminal finds garden through the link instead (or finds a different garden)."""
    program_folder = os.path.realpath(os.path.dirname(program_command))
    entries = (env_path if env_path is not None else os.environ.get("PATH", "")).split(os.pathsep)
    return os.pathsep.join(entry for entry in entries if entry and os.path.realpath(entry) != program_folder)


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
    link = choose_link(program_command, system_link, user, env_path)
    found_on_path = on_path_command(env_path)
    in_new_terminal = on_path_command(without_program_folder(program_command, env_path))
    return {"command": program_command, "link": link, "state": state(link, program_command, "linux"),
            "stale": stale(link, program_command, system_link, user), "which": found_on_path,
            "which_ok": bool(found_on_path) and os.path.realpath(found_on_path) == os.path.realpath(program_command),
            "which_is_garden": bool(found_on_path) and is_this_garden(found_on_path, program_command),
            "new_terminal_which": in_new_terminal,
            "new_terminal_is_garden": bool(in_new_terminal) and is_this_garden(in_new_terminal, program_command),
            **_give_way(program_command, link, env_path)}


def different_gardens(program_command, env_path=None):
    """Every program called garden on PATH that isn't this garden (#224), in PATH order. Read, never run."""
    found, seen = [], set()
    for folder in (env_path if env_path is not None else os.environ.get("PATH", "")).split(os.pathsep):
        candidate = os.path.join(folder, "garden") if folder else None
        if not candidate or not (os.path.isfile(candidate) and os.access(candidate, os.X_OK)):
            continue
        real = os.path.realpath(candidate)
        if real not in seen and not is_this_garden(candidate, program_command):
            found.append(candidate)
        seen.add(real)
    return found


def _give_way(program_command, link, env_path=None):
    """When someone else's `garden` is installed, this garden gives it a wide berth (the maintainer on #220,
    2026-12-12): no `garden` link of ours on PATH, only `garden-plan`, a link to this install's garden-plan. A
    `garden` link already made to this program stays. Either way `garden-plan` gets its link beside `garden`'s."""
    others = different_gardens(program_command, env_path)
    plan_command = program_command + "-plan"
    plan_link = os.path.join(os.path.dirname(link), os.path.basename(plan_command))
    return {"different_gardens": others,
            "give_way": bool(others) and state(link, program_command, "linux") != "ok",
            "plan": {"command": plan_command, "link": plan_link, "state": state(plan_link, plan_command, "linux")}}


def links_to_make(info):
    """[(link, command)] that repair() would make or mend: garden's (unless it gives way) and garden-plan's."""
    if info["state"] == "windows":
        return []
    wanted = []
    if not info.get("give_way") and info["state"] in ("missing", "wrong", "dangling"):
        wanted.append((info["link"], info["command"]))
    plan = info.get("plan")
    if plan and plan["state"] in ("missing", "wrong", "dangling") and os.path.exists(plan["command"]):
        wanted.append((plan["link"], plan["command"]))
    return wanted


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
    if info.get("give_way"):
        return _findings_giving_way(info)
    out = []
    program_command, link, link_state = info["command"], info["link"], info["state"]
    if link_state == "windows":
        out.append(("ok", "%s (%s)" % (STATES[link_state], os.path.dirname(program_command)), None))
    elif link_state == "ok":
        out.append(("ok", "%s %s" % (link, STATES[link_state]), None))
    elif link_state == "not-a-link":
        out.append(("warn", describe(link, program_command), "move that file away, then: garden doctor --fix-link"))
    else:
        out.append(("warn", describe(link, program_command), "garden doctor --fix-link (or: ln -sfn %s %s)" % (program_command, link)))
    for path, _ in info["stale"]:
        out.append(("warn", describe(path, program_command), remove_hint(path)))
    if link_state != "windows" and link and not on_path(os.path.dirname(link)):
        d = os.path.dirname(link)
        out.append(("warn", "%s is not on your PATH" % d,
                    "open a new login shell (Debian's ~/.profile adds ~/.local/bin once it exists)"
                    if d == os.path.dirname(user_link()) else "add %s to PATH in ~/.profile" % d))
    if not info["which"]:
        out.append(("warn", "no `garden` on your PATH", None))
    elif info["which_ok"]:
        out.append(("ok", "`garden` on your PATH runs this program (%s)" % info["which"], None))
    elif info.get("which_is_garden", True):
        out.append(("warn", "`garden` on your PATH is %s, not this program (%s)" % (info["which"], program_command),
                    "fix or remove that one; if your shell still runs an old path, `hash -r`"))
    else:
        out.append(_different_garden(info["which"], "`garden` on your PATH", program_command))
    new_terminal = info.get("new_terminal_which")
    if (new_terminal and not info.get("new_terminal_is_garden", True)
            and os.path.realpath(new_terminal) != os.path.realpath(info["which"] or "")):
        out.append(_different_garden(new_terminal, "in a new terminal (without this virtualenv), `garden`",
                                     program_command))
    out.extend(_plan_findings(info))
    return out


def _findings_giving_way(info):
    """Someone else's `garden` is installed: say so as fine (it is), and report garden-plan's link instead."""
    other = info["different_gardens"][0]
    name = known_other(other)
    out = [("ok", "`garden` is left to another program, %s%s; this garden answers to `garden-plan` (%s)"
            % (other, " (%s)" % name if name else "", DIFFERENT_GARDEN_PAGE), None)]
    if info["which_ok"]:
        out.append(("ok", "`garden` runs this program while its virtualenv is active (%s)" % info["which"], None))
    return out + _plan_findings(info, required=True)


def _plan_findings(info, required=False):
    """garden-plan's link: ok, or a WARN with the fix. Only reported when it's there, or needed (giving way)."""
    plan = info.get("plan")
    if not plan or info["state"] == "windows":
        return []
    if plan["state"] == "ok":
        return [("ok", "%s %s" % (plan["link"], STATES["ok"]), None)]
    if not required and plan["state"] == "missing":
        return [("warn", "%s: no command there, so `garden-plan` works only while the virtualenv is active"
                 % plan["link"], "garden doctor --fix-link (or: ln -sfn %s %s)" % (plan["command"], plan["link"]))]
    if plan["state"] == "not-a-link":
        return [("warn", describe(plan["link"], plan["command"]), "move that file away, then: garden-plan doctor --fix-link")]
    return [("warn", describe(plan["link"], plan["command"]),
             "garden-plan doctor --fix-link (or: ln -sfn %s %s)" % (plan["command"], plan["link"]))]


def _different_garden(found, where, program_command):
    """A WARN for a different program called garden first on PATH (#224): which one, and what to do."""
    name = known_other(found)
    return ("warn", "%s is a different program, not this program: %s%s" % (where, found, " (%s)" % name if name else ""),
            "see %s; meanwhile `garden-plan` always runs this one (%s-plan)" % (DIFFERENT_GARDEN_PAGE, program_command))


def needs_repair(info):
    """True when the survey found a link that garden can make or mend (missing, wrong, dangling): garden's, unless
    it gives way to another program called garden, and garden-plan's."""
    return bool(links_to_make(info))


def repair(info, dry_run=False):
    """Make or mend the link a survey() found missing or wrong. No prompts: the caller has decided.

    Returns {"action", "link", "command", "error", "link_folder_on_path", "survey"}; action is "nothing" (nothing to
    do), "would link" (dry run), "linked" or "failed" (error says why and what to run by hand); survey is the state
    after the repair."""
    wanted = links_to_make(info)
    first_link, first_command = wanted[0] if wanted else (info["link"], info["command"])
    result = {"action": "nothing", "link": first_link, "command": first_command, "links": wanted, "error": None,
              "link_folder_on_path": None, "survey": info}
    if not wanted:
        return result

    if dry_run:
        result["action"] = "would link"
        return result

    for link, program_command in wanted:
        try:
            fix(link, program_command)
        except GardenError as error:
            result["action"] = "failed"
            result["error"] = str(error)
            return result

    result["action"] = "linked"
    result["link_folder_on_path"] = on_path(os.path.dirname(first_link))
    result["survey"] = survey(info["command"])
    return result

