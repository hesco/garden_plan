"""`garden dev gh-auth [revoke|status]`: let a try shell's `gh` use your own sign-in, until you revoke it (#317).

  garden dev gh-auth            # in a try shell: gh uses your sign-in from the next prompt, and keeps it
  garden dev gh-auth status     # which is in effect, and where your sign-in is
  garden dev gh-auth revoke     # back to none, from the next prompt

A try's HOME is its own, so `gh` there can't see the sign-in kept in your real home. A try starts without it (the PR's
code under test can't use it unasked); this turns it on for that try, and only that one.
"""
import argparse
import os
import shutil

from . import dev_try
from .cli import OK

# The examples above keep their lines.
FORMATTER = argparse.RawDescriptionHelpFormatter
TARGET, NAME, HELP = "dev", "gh-auth", "in a try shell: let gh use your own sign-in, until `revoke` (status: which is on)"
ACTIONS = ("grant", "revoke", "status")


def add_arguments(parser):
    parser.add_argument("action", nargs="?", default="grant", choices=ACTIONS,
                        help="grant (the default), revoke, or status")
    parser.add_argument("--config-dir", metavar="DIR",
                        help="your gh settings folder, if not ~/.config/gh in your real home")


def real_home():
    """Your own home, not the try's: the try shell says where it is; else the account's home folder."""
    said = os.environ.get("GARDEN_TRY_REAL_HOME")
    if said:
        return said

    # A try made before #317 says it only through git's settings, which it reads from your real home.
    git_settings = os.environ.get("GIT_CONFIG_GLOBAL")
    if git_settings:
        return os.path.dirname(git_settings)
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_dir
    except (ImportError, KeyError):
        return os.path.expanduser("~")


def your_gh_settings(config_dir=None):
    return os.path.abspath(config_dir) if config_dir else os.path.join(real_home(), ".config", "gh")


def signed_in(gh_settings):
    """gh keeps its sign-ins in hosts.yml; with none there, there's nothing to share."""
    return os.path.isfile(os.path.join(gh_settings, "hosts.yml"))


def grant_file(try_folder):
    return os.path.join(try_folder, dev_try.GH_AUTH_FILE)


def granted(try_folder):
    """The gh settings folder this try's shell uses, or None."""
    try:
        with open(grant_file(try_folder), encoding="utf-8") as grant:
            return grant.read().strip() or None
    except OSError:
        return None


def shell_follows(try_folder):
    """True when this try's shell re-reads the grant at every prompt; a try made before #317's change doesn't."""
    try:
        with open(os.path.join(try_folder, "env"), encoding="utf-8") as env_file:
            return dev_try.GH_AUTH_HOOK in env_file.read()
    except OSError:
        return False


SHIM = """#!/bin/sh
# garden dev gh-auth (#317): the real gh, with your own sign-in while this try is granted it. A GH_CONFIG_DIR set
# already (by hand, by the try shell's prompt, or by a test) is left as it is.
if [ -z "$GH_CONFIG_DIR" ] && [ -f "{grant}" ]; then
    GH_CONFIG_DIR="$(cat "{grant}")"
    export GH_CONFIG_DIR
fi
exec "{real_gh}" "$@"
"""


def real_gh(try_folder):
    """The gh on PATH that isn't this try's own stand-in."""
    try_bin = os.path.join(try_folder, "venv", "bin")
    others = [folder for folder in os.environ.get("PATH", "").split(os.pathsep)
              if folder and os.path.abspath(folder) != os.path.abspath(try_bin)]
    return shutil.which("gh", path=os.pathsep.join(others))


def install_shim(try_folder):
    """A `gh` first on the try's PATH that reads the grant at every call: so the grant works at once, in any try
    shell (one made before gh-auth too), and for garden's own calls to gh. False when there's no gh to stand in for."""
    found = real_gh(try_folder)
    try_bin = os.path.join(try_folder, "venv", "bin")
    if not found or not os.path.isdir(try_bin):
        return False

    shim = os.path.join(try_bin, "gh")
    with open(shim, "w", encoding="utf-8") as shim_file:
        shim_file.write(SHIM.format(grant=grant_file(try_folder), real_gh=found))
    os.chmod(shim, 0o755)
    return True


def change(action, try_folder, gh_settings):
    """Grant, revoke or report, for one try. Returns what to say, line by line."""
    if try_folder is None:
        return ["You're in your own shell, which already uses your gh sign-in (%s): gh-auth is for try shells."
                % gh_settings]

    if action == "status":
        current = granted(try_folder)
        return ["gh in this try uses: %s" % (current or "no sign-in (garden dev gh-auth to use yours)")]

    if action == "revoke":
        if os.path.exists(grant_file(try_folder)):
            os.remove(grant_file(try_folder))
        lines = ["Revoked: gh in this try has no sign-in."]
        if not shell_follows(try_folder):
            lines.append("If you exported GH_CONFIG_DIR in this shell yourself, also run:  unset GH_CONFIG_DIR")
        return lines

    with open(grant_file(try_folder), "w", encoding="utf-8") as grant:
        grant.write(gh_settings + "\n")
    shimmed = install_shim(try_folder)

    lines = ["gh in this try now uses your sign-in (%s), until garden dev gh-auth revoke." % gh_settings]
    if not signed_in(gh_settings):
        lines.append("WARN: there is no gh sign-in in %s yet: run gh auth login in your own shell (not this one)."
                     % gh_settings)
    if not shell_follows(try_folder):
        if shimmed:
            lines.append("This try's shell was made by an older garden dev try: run this once now (harmless if not needed):"
                         "  hash -r")
        else:
            lines.append('This try\'s shell can\'t follow it by itself; run once:  export GH_CONFIG_DIR="%s"'
                         % gh_settings)
    return lines


def run(a, out):
    for line in change(a.action, dev_try.current_try(), your_gh_settings(a.config_dir)):
        out.info(line)
    return OK

# dev_gh_auth.py: a try shell's gh, with or without your sign-in (#317).
#
# How it sticks
#   The grant is a file in the try's folder (dev_try.GH_AUTH_FILE) holding your gh settings folder. Two things read it:
#   a `gh` stand-in in the try's venv/bin (first on the try's PATH), which sets GH_CONFIG_DIR from it before running
#   the real gh, at every call; and, in tries made by a garden that has gh-auth, a function the try shell's rc file
#   (dev_try.env_text) runs at every prompt, which exports GH_CONFIG_DIR or unsets it. The stand-in is what makes it
#   work in a try shell made by an older `garden dev try` (as a PR's own try is, until the PR is merged into the
#   checkout that makes the tries). It lasts through exit and re-entry, until revoke or garden dev try --clean.
# Outside a try
#   Nothing to do: your own shell's gh already finds your sign-in.
