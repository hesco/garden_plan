"""`garden dev try N`: a clean, throwaway environment for trying pull request N (#176, ported from scripts/garden-try).

  garden dev try 82            # PR #82: its code, a venv, a fresh HOME, the 2027 fixture garden, then its shell
  garden dev try 82            # again (after `exit`): back into the same try, no setup
  garden dev try 82 --empty    # a new, empty garden from `garden init` instead of the 2027 fixture
  garden dev try 82 --new      # a fresh try even though one for #82 exists
  garden dev try 82 --ref BR   # local branch BR instead of fetching the PR from GitHub (works offline)
  garden dev try --clean       # afterwards: this checkout's tries, worktrees and try-* branches (#156)
  garden dev try --clean-all   # every try on this machine, whichever checkout made it

The try shell's prompt starts with (try #82); `exit` returns you to your own shell, venv and all. When it opens, it
checks that `garden` is the try's own (#161). Every try shell shares one history, ~/.garden_try_history, saved after
each command and kept by --clean. The try you are in is never removed by --clean or --clean-all.
Re-entering a try says which commit it is at and whether its pull request has moved on since (then
`garden dev try N --new` gets the current code; or, inside the try, a plain `git pull` in its code folder, whose
branch follows the pull request).

Nothing of yours is touched: the PR's code is a git worktree, garden is installed into its own venv, and HOME is a
fresh folder, so `garden init` cannot change your default garden and nothing reads your ~/.config/garden. Your git
identity, Playwright's browsers and your ~/.bashrc (aliases, prompt) are still found, and the packages of the venv you
run it from (or the checkout's .venv) are available after the try's own: Playwright, for the report, is usually there.

It needs a git checkout of garden (this program's own folder, or GARDEN_REPO) and bash for the try shell. Tries are
made in the system's temporary folder, or GARDEN_TRY_ROOT.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile

from . import paths
from .cli import OK, ERROR, USAGE, NOTHING

FORMATTER = argparse.RawDescriptionHelpFormatter        # the examples above keep their lines
TARGET, NAME, HELP = "dev", "try", "try a pull request in a throwaway worktree, venv and HOME, then open its shell"
PREFIX = "garden-try-"
HISTORY_NAME = ".garden_try_history"
FIXTURE = os.path.join("tests", "fixtures", "garden_plan_2027.ods")
GH_AUTH_FILE = "gh-auth"
GH_AUTH_HOOK = "garden_try_gh_auth"


class TryError(Exception):
    """Something the user can fix, said in one message (exit 2, as the script did)."""


def add_arguments(parser):
    parser.add_argument("pr", nargs="?", metavar="N", help="the pull request's number")
    parser.add_argument("--empty", action="store_true", help="a new, empty garden instead of the 2027 fixture")
    parser.add_argument("--new", action="store_true", help="a fresh try even though one for N exists")
    parser.add_argument("--no-shell", action="store_true", help="set up (or find) the try, but don't open its shell")
    parser.add_argument("--ref", metavar="BRANCH", help="try this local branch or commit instead of fetching PR N")
    parser.add_argument("--clean", action="store_true", help="remove this checkout's tries, worktrees and try-* branches")
    parser.add_argument("--clean-all", action="store_true", help="remove every try on this machine")


# ----------------------------------------------------------------------------------------------- where things are
def repository():
    """The git checkout of garden the tries are made from: GARDEN_REPO, else this program's own folder."""
    folder = os.path.abspath(os.environ.get("GARDEN_REPO") or paths.code_root())
    if not is_git_checkout(folder):
        raise TryError("%s is not a git checkout of garden: clone it (git clone https://github.com/hesco/garden_plan) "
                       "and run garden from there, or set GARDEN_REPO" % folder)
    return folder


def is_git_checkout(folder):
    result = subprocess.run(["git", "-C", folder, "rev-parse", "--git-dir"], capture_output=True, text=True)
    return result.returncode == 0


def try_root():
    """Where tries are made: GARDEN_TRY_ROOT (tests use it), else the system's temporary folder."""
    return os.path.abspath(os.environ.get("GARDEN_TRY_ROOT") or tempfile.gettempdir())


def history_file():
    return os.path.join(os.path.expanduser("~"), HISTORY_NAME)


def all_tries(root):
    """Every try folder under root: [(path, pr number)]."""
    found = []
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        match = re.match(r"^%s(\d+)-" % re.escape(PREFIX), name)
        if match and os.path.isdir(os.path.join(root, name)):
            found.append((os.path.join(root, name), match.group(1)))
    return found


def newest_try(root, pr):
    """The most recent try folder for PR pr, or None."""
    folders = [path for path, number in all_tries(root) if number == str(pr)]
    return max(folders, key=os.path.getmtime) if folders else None


def made_from(try_folder):
    """The checkout a try was made from (#156), or None for a try made before tries recorded it."""
    record = os.path.join(try_folder, "repository")
    if not os.path.exists(record):
        return None
    with open(record, encoding="utf-8") as record_file:
        return record_file.read().strip()


def current_try():
    """The try folder whose shell this runs in, or None."""
    folder = os.environ.get("GARDEN_TRY_FOLDER")
    return os.path.abspath(folder) if folder else None


# ----------------------------------------------------------------------------------------------- making a try
def make_try(repo, root, pr, ref=None, empty=False, say=print):
    """Set up a try for PR pr (or ref) under root: the code, a venv, a fresh HOME, a garden, its env file. Returns
    the try folder. The env file is written last, so a setup that stops half-way leaves no try to enter."""
    os.makedirs(root, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="%s%s-" % (PREFIX, pr), dir=root)
    with open(os.path.join(folder, "repository"), "w", encoding="utf-8") as record:
        record.write(repo + "\n")

    say("== PR #%s's code" % pr)
    add_worktree(repo, folder, pr, ref)
    copy_postal_tables(repo, folder)

    say("== garden in its own venv")
    yours = your_venv(repo)
    venv = make_venv(folder, say, yours)
    if yours:
        say("   with your venv's packages too (Playwright and the like): %s" % yours)
    else:
        say("   (no venv of yours found: if the report needs Playwright, run garden dev try from your venv)")

    say("== a fresh HOME")
    os.makedirs(os.path.join(folder, "home"), exist_ok=True)
    partial = os.path.join(folder, "env.partial")
    with open(partial, "w", encoding="utf-8") as env_file:
        env_file.write(env_text(folder, pr, os.path.expanduser("~"), yours))

    say("== a garden")
    make_garden(folder, venv, empty, say)
    os.replace(partial, os.path.join(folder, "env"))
    return folder


def add_worktree(repo, folder, pr, ref):
    branch = "try-%s-%s" % (pr, os.path.basename(folder))
    if ref:
        git(repo, "branch", branch, ref)
    else:
        git(repo, "fetch", "-q", "origin", "pull/%s/head:%s" % (pr, branch))
        git(repo, "config", "branch.%s.remote" % branch, "origin")              # so a plain `git pull` in the try
        git(repo, "config", "branch.%s.merge" % branch, "refs/pull/%s/head" % pr)  # brings the PR's newer commits
    git(repo, "worktree", "add", "-q", os.path.join(folder, "code"), branch)


def copy_postal_tables(repo, folder):
    """Your postal-code tables (gitignored, built once) come along, so the try finds zones and frost dates."""
    zones = os.path.join(repo, "data", "zones")
    if os.path.isdir(zones):
        shutil.copytree(zones, os.path.join(folder, "code", "data", "zones"), dirs_exist_ok=True)


def make_venv(folder, say, yours=None):
    """A venv with the try's garden installed. Offline, pip can't build it: the source is linked instead (a .pth file
    and a `garden` launcher), as ci/run_tests.sh does, so a try still works without the network (rule 9).

    Your venv's packages are linked in before garden is installed, so pip finds its dependencies there and downloads
    or builds nothing (#313: linked after, every try fetched matplotlib and the rest again)."""
    venv = os.path.join(folder, "venv")
    subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", venv], check=True)
    if yours:
        link_packages(venv, yours)
    code = os.path.join(folder, "code")
    installed = subprocess.run([venv_program(venv, "pip"), "install", "-q", "--no-build-isolation", "-e", code],
                               capture_output=True, text=True)
    if installed.returncode != 0:
        say("   (pip couldn't install it, offline?: linking the source instead)")
        link_source(venv, code)
    return venv


def venv_program(venv, name):
    folder = "Scripts" if os.name == "nt" else "bin"
    return os.path.join(venv, folder, name)


def site_packages(python):
    result = subprocess.run([python, "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
                            capture_output=True, text=True, check=True)
    return result.stdout.strip()


def link_source(venv, code):
    with open(os.path.join(site_packages(venv_program(venv, "python")), "garden-source.pth"), "w") as pth:
        pth.write(code + "\n")
    launcher = venv_program(venv, "garden")
    with open(launcher, "w", encoding="utf-8") as script:
        script.write('#!/bin/sh\nexec "%s" -m garden "$@"\n' % venv_program(venv, "python"))
    os.chmod(launcher, 0o755)


def your_venv(repo):
    """The venv you ran this from, else the checkout's .venv. Inside a try shell, the venv that try was made from
    (GARDEN_TRY_YOUR_VENV). Never another try's venv."""
    candidate = os.environ.get("GARDEN_TRY_YOUR_VENV") or os.environ.get("VIRTUAL_ENV") or os.path.join(repo, ".venv")
    if os.path.basename(os.path.dirname(candidate)).startswith(PREFIX):
        return None
    return candidate if os.path.exists(venv_program(candidate, "python")) else None


def link_packages(venv, yours):
    """Packages Debian doesn't ship (Playwright, for the report) are usually in your own venv: a .pth file adds its
    site-packages after the try's own, so the try's garden still comes first and nothing is downloaded (#132)."""
    with open(os.path.join(site_packages(venv_program(venv, "python")), "your-venv.pth"), "w") as pth:
        pth.write(site_packages(venv_program(yours, "python")) + "\n")


def env_text(folder, pr, real_home, yours):
    """The try shell's rc file: your ~/.bashrc first, then the try's HOME, venv and history, then the check that
    `garden` is the try's own (#161)."""
    try_garden = venv_program(os.path.join(folder, "venv"), "garden")
    return """# garden dev try's shell for PR #{pr}. Bash reads it as the shell's rc file.
if [ -f "{real_home}/.bashrc" ]; then
    . "{real_home}/.bashrc"                                  # your aliases and prompt, before HOME changes
fi
export HOME="{folder}/home"
export XDG_CONFIG_HOME="{folder}/home/.config"
export XDG_CACHE_HOME="{folder}/home/.cache"
export GIT_CONFIG_GLOBAL="{real_home}/.gitconfig"
export PLAYWRIGHT_BROWSERS_PATH="${{PLAYWRIGHT_BROWSERS_PATH:-{real_home}/.cache/ms-playwright}}"
export VIRTUAL_ENV="{folder}/venv"
export PATH="{folder}/venv/bin:$PATH"
unset GARDEN_HOME
eval "$(garden gardens shell-init 2>/dev/null)"           # garden gardens open works here, if this PR has it (#211)
# The try garden is this shell's garden from any folder, ../code included, as `garden gardens open` would make it;
# a garden.toml in or above the current folder still wins (#524).
export GARDEN_OPEN="{folder}/garden"
export GARDEN_OPEN_NAME="try #{pr}"
export GARDEN_TRY_PR="{pr}"                                  # this is a try shell (garden dev try warns before nesting)
export GARDEN_TRY_FOLDER="{folder}"                          # --clean never removes the try you are in (#156)
export GARDEN_TRY_YOUR_VENV="{yours}"                        # the venv it was made from, for a try made inside it
export HISTFILE="{real_home}/{history}"                      # one history for every try, kept by --clean
shopt -s histappend
PROMPT_COMMAND="history -a${{PROMPT_COMMAND:+; $PROMPT_COMMAND}}"   # saved after each command
export GARDEN_TRY_REAL_HOME="{real_home}"
# garden dev gh-auth (#317): at every prompt, gh uses your own sign-in if this try was granted it. Only a sign-in
# the hook set is taken back on revoke: a GH_CONFIG_DIR you export yourself stays, so it works in a try of a PR
# whose code has no gh-auth (@hesco, 2026-12-20).
{hook}() {{
    if [ -f "{folder}/{grant}" ]; then
        export GH_CONFIG_DIR="$(cat "{folder}/{grant}")"
        GARDEN_TRY_GH_GRANTED="$GH_CONFIG_DIR"
    elif [ -n "$GARDEN_TRY_GH_GRANTED" ]; then
        if [ "$GH_CONFIG_DIR" = "$GARDEN_TRY_GH_GRANTED" ]; then
            unset GH_CONFIG_DIR
        fi
        unset GARDEN_TRY_GH_GRANTED
    fi
}}
# A try starts without your sign-in, whatever the shell it was opened from had (#317 Q1).
unset GH_CONFIG_DIR
{hook}
PROMPT_COMMAND="{hook}; $PROMPT_COMMAND"
PS1="(try #{pr}) $PS1"
hash -r
found=$(type -P garden)                                      # the program on PATH, not the shell function (#266)
if [ "$found" = "{try_garden}" ]; then
    echo "ok 1 - \\`which garden\\` found expect path: $found"
else
    echo "not ok 1 - \\`which garden\\` found ${{found:-nothing}}, expected {try_garden}:" \\
         "something in your ~/.bashrc puts another garden first on PATH"
fi
cd "{folder}/garden" 2>/dev/null || true
""".format(pr=pr, folder=folder, real_home=real_home, yours=yours or "", history=HISTORY_NAME, try_garden=try_garden,
           hook=GH_AUTH_HOOK, grant=GH_AUTH_FILE)


def try_environment(folder):
    """The environment the try's own commands run in during setup (what the env file sets, without bash)."""
    environment = dict(os.environ)
    environment.update(HOME=os.path.join(folder, "home"), XDG_CONFIG_HOME=os.path.join(folder, "home", ".config"),
                       XDG_CACHE_HOME=os.path.join(folder, "home", ".cache"), VIRTUAL_ENV=os.path.join(folder, "venv"),
                       PATH=os.path.join(folder, "venv", "bin") + os.pathsep + environment.get("PATH", ""))
    environment.pop("GARDEN_HOME", None)
    return environment


def make_garden(folder, venv, empty, say):
    garden = venv_program(venv, "garden")
    environment = try_environment(folder)
    garden_folder = os.path.join(folder, "garden")
    if empty:
        run_garden([garden, "init", garden_folder, "--postal", "66044", "--non-interactive", "--no-default",
                    "--no-link"], environment, say)
        return
    run_garden([garden, "init", garden_folder, "--year", "2027", "--non-interactive", "--no-default", "--no-link"],
               environment, None)
    run_garden([garden, "--data-dir", os.path.join(garden_folder, "data"), "-y", "-q", "data", "import-ods",
                os.path.join(folder, "code", FIXTURE)], environment, None)
    say("the 2027 fixture garden (your workbook's plan)")


def run_garden(command, environment, say):
    result = subprocess.run(command, env=environment, capture_output=True, text=True)
    if result.returncode != 0:
        raise TryError("%s failed: %s" % (" ".join(command[1:3]), (result.stderr or result.stdout).strip()))
    if say and result.stdout.strip():
        say(result.stdout.rstrip())


def git(repo, *arguments):
    result = subprocess.run(["git", "-C", repo] + list(arguments), capture_output=True, text=True)
    if result.returncode != 0:
        raise TryError("git %s failed: %s" % (" ".join(arguments), (result.stderr or result.stdout).strip()))
    return result.stdout


# ----------------------------------------------------------------------------------------------- is the try current?
def try_commit(folder):
    """The commit the try's code is at, or None."""
    result = subprocess.run(["git", "-C", os.path.join(folder, "code"), "rev-parse", "HEAD"], capture_output=True,
                            text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def pr_head(repo, pr, timeout=10):
    """The commit PR pr's head is at on origin (refs/pull/N/head), or None when origin can't be reached in time.
    `git ls-remote` needs neither gh nor a token."""
    try:
        result = subprocess.run(["git", "-C", repo, "ls-remote", "origin", "refs/pull/%s/head" % pr],
                                capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    fields = result.stdout.split()
    return fields[0] if result.returncode == 0 and fields else None


def freshness(repo, folder, pr):
    """{"try": commit, "pr": commit or None, "stale": bool}: whether the PR has moved on since this try was made
    (#176: a stale try's checks fail for that reason alone)."""
    mine, theirs = try_commit(folder), pr_head(repo, pr)
    return {"try": mine, "pr": theirs, "stale": bool(mine and theirs and mine != theirs)}


# ----------------------------------------------------------------------------------------------- the try shell
def check_env_file(folder, pr):
    """The try's env file exists and parses; else a message saying how to make a fresh try."""
    env_file = os.path.join(folder, "env")
    if not os.path.isfile(env_file) or not os.access(env_file, os.R_OK):
        raise TryError("%s is missing or unreadable: the try for #%s was not finished. Make a fresh one: "
                       "garden dev try %s --new" % (env_file, pr, pr))
    bash = shutil.which("bash")
    if bash and subprocess.run([bash, "-n", env_file], capture_output=True).returncode != 0:
        raise TryError("%s does not parse. Make a fresh one: garden dev try %s --new" % (env_file, pr))
    return env_file


def open_shell(folder, pr, wanted, say):
    """Start the try's shell (replacing this process) when on a terminal, else say how to open it."""
    env_file = check_env_file(folder, pr)
    bash = shutil.which("bash")
    if not wanted or not sys.stdin.isatty() or not sys.stdout.isatty() or not bash:
        reason = "" if bash else " (bash is needed for the try shell)"
        say("Ready%s. Open its shell with:  garden dev try %s    (code: %s)" % (reason, pr, os.path.join(folder, "code")))
        return
    say("== the try shell for #%s; `exit` returns you to your own shell. Code: %s" % (pr, os.path.join(folder, "code")))
    sys.stdout.flush()
    os.execv(bash, [bash, "--rcfile", env_file, "-i"])


# ----------------------------------------------------------------------------------------------- cleaning up
def clean(repo, root, everything=False):
    """Remove tries, their worktrees and try-* branches: this checkout's (#156), or every one. The try you are in is
    kept. Returns {"removed": [...], "kept_current": folder or None, "kept_other": [...]}."""
    current = current_try()
    removed, kept_other, kept_current = [], [], None
    for folder, _pr in all_tries(root):
        origin = made_from(folder)
        if folder == current:
            kept_current = folder
            continue
        if not everything and origin != repo:
            kept_other.append(folder)
            continue
        remove_try(origin or repo, folder)
        removed.append(folder)

    subprocess.run(["git", "-C", repo, "worktree", "prune"], capture_output=True)
    delete_unused_try_branches(repo)
    return {"removed": removed, "kept_current": kept_current, "kept_other": kept_other}


def remove_try(repo, folder):
    code = os.path.join(folder, "code")
    if os.path.isdir(code):
        subprocess.run(["git", "-C", repo, "worktree", "remove", "--force", code], capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


def delete_unused_try_branches(repo):
    """try-* branches no worktree uses any more (a kept try keeps its own: git won't delete a checked-out branch)."""
    listed = subprocess.run(["git", "-C", repo, "branch", "--list", "try-*", "--format=%(refname:short)"],
                            capture_output=True, text=True).stdout.split()
    for branch in listed:
        subprocess.run(["git", "-C", repo, "branch", "-D", branch], capture_output=True)


# ----------------------------------------------------------------------------------------------- the command
def run(a, out):
    try:
        return try_command(a, out)
    except TryError as problem:
        out.err("garden dev try: %s" % problem)
        return USAGE


def try_command(a, out):
    if a.clean or a.clean_all:
        return report_clean(a, out)

    if not a.pr:
        out.err("garden dev try: which pull request? garden dev try N (--help for the rest)")
        return USAGE
    if not a.pr.isdigit():
        raise TryError("'%s' is not a pull request number. garden dev try N [--empty] [--new] [--no-shell]" % a.pr)

    if not is_git_checkout(os.environ.get("GARDEN_REPO") or paths.code_root()):
        out.err("garden dev try needs a git checkout of garden: git clone https://github.com/hesco/garden_plan, then "
                "run garden from there (or set GARDEN_REPO). An installed garden can't try pull requests.")
        return NOTHING
    repo = repository()
    root = try_root()

    if os.environ.get("GARDEN_TRY_PR"):
        out.err("garden dev try: note: you're inside try #%s's shell, so this one opens inside it. `exit` twice gets "
                "you back to your own shell." % os.environ["GARDEN_TRY_PR"])

    existing = newest_try(root, a.pr)
    if existing and not a.new:
        out.info("== the try for #%s made earlier: %s (garden dev try %s --new for a fresh one)" % (a.pr, existing, a.pr))
        report_freshness(repo, existing, a.pr, out)
        open_shell(existing, a.pr, not a.no_shell, out.info)
        return OK

    if a.dry_run:
        out.info("Would set up a try for #%s in %s." % (a.pr, root))
        return OK
    folder = make_try(repo, root, a.pr, ref=a.ref, empty=a.empty, say=out.info)
    out.info("   this try is at %s" % (try_commit(folder) or "?")[:7])
    out.info("")
    open_shell(folder, a.pr, not a.no_shell, out.info)
    return OK


def report_freshness(repo, folder, pr, out):
    """Say which commit the try is at and which the PR is at now, and warn when they differ."""
    found = freshness(repo, folder, pr)
    short = lambda commit: commit[:7] if commit else "?"
    if found["pr"] is None:
        out.info("   this try is at %s (couldn't reach origin to compare with #%s's head)" % (short(found["try"]), pr))
    elif found["stale"]:
        out.err("WARN  #%s has new commits since this try: the try is at %s, the pull request at %s. "
                "For the current code: exit, then garden dev try %s --new" % (pr, short(found["try"]),
                                                                              short(found["pr"]), pr))
    else:
        out.info("   this try is at %s, #%s's head: current" % (short(found["try"]), pr))


def report_clean(a, out):
    repo = repository()
    root = try_root()
    if a.dry_run:
        out.info("Would remove %s tries in %s." % ("every one of the" if a.clean_all else "this checkout's", root))
        return OK
    result = clean(repo, root, everything=a.clean_all)
    out.info("Removed %d try folder(s), their worktrees and try-* branches%s."
             % (len(result["removed"]), "" if a.clean_all else " made from %s" % repo))
    if result["kept_current"]:
        out.info("Kept the try you are in: %s" % result["kept_current"])
    if result["kept_other"]:
        out.info("Kept %d made elsewhere (another checkout, or before tries recorded theirs): "
                 "garden dev try --clean-all removes them." % len(result["kept_other"]))
    out.info("Your try history (%s) is kept." % history_file())
    return OK
