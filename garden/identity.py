"""Who the commits in your garden's git history are by: a name and an email, as git needs them.

git refuses to commit without a name and an email ("Author identity unknown"). Most people who keep their plan in git
have set them globally already (~/.gitconfig); for someone who hasn't, `garden save --init-local` asks for them once,
suggesting $USER and $EMAIL, and asks whether to set them globally (the default) or for this garden only (#167 Q1).
garden keeps nothing of its own: the answer goes straight into git's config. Without a terminal to ask at (--yes, a
script, the GUI before it has its own form), garden uses the suggestions for this garden only, since nobody agreed
to a change to their global settings, and says how to change them: rule 9, a reminder rather than a refusal.

Plain functions, no prompting: the caller asks (cli.ask), so a GUI can ask in its own way (#25).
"""
import getpass
import os
import socket
import subprocess


def configured(repository):
    """The (name, email) git would use in this repository, from any of its config levels; None for one not set."""
    return config_value(repository, "user.name"), config_value(repository, "user.email")


def config_value(repository, key):
    """One git config value as this repository sees it (its own, then global, then system), or None."""
    result = subprocess.run(["git", "-C", repository, "config", "--get", key], capture_output=True, text=True)
    value = result.stdout.strip()
    return value or None


def from_environment():
    """True when GIT_AUTHOR_* and GIT_COMMITTER_* already give git a name and email (CI, tests): nothing to ask."""
    needed = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
    return all(os.environ.get(variable) for variable in needed)


def missing(repository):
    """The parts git still needs, as a list of "name" / "email"; empty when it can commit."""
    if from_environment():
        return []

    name, email = configured(repository)
    gaps = []
    if not name:
        gaps.append("name")
    if not email:
        gaps.append("email")
    return gaps


SCOPES = ("global", "garden")                                # git config --global, or this repository's own


def default_name():
    """The account's full name where the system keeps one (Unix GECOS), else the login name ($USER)."""
    login = getpass.getuser()
    try:
        import pwd                                            # Unix only; Windows falls back to the login name
        full_name = pwd.getpwnam(login).pw_gecos.split(",")[0].strip()
    except (ImportError, KeyError):
        full_name = ""
    return full_name or login


def default_email():
    """$EMAIL when the system sets it, else login@hostname: a placeholder git accepts, shown so the user can give a
    real one."""
    return os.environ.get("EMAIL") or "%s@%s" % (getpass.getuser(), socket.gethostname() or "localhost")


def save(repository, name, email, scope="garden"):
    """Write the name and email into git's config: scope "global" (~/.gitconfig, every repository on this machine)
    or "garden" (this repository's own .git/config)."""
    where = ["--global"] if scope == "global" else []
    for key, value in (("user.name", name), ("user.email", email)):
        if value:
            subprocess.run(["git", "-C", repository, "config"] + where + [key, value], check=True)
