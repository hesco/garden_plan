"""Upgrading garden: is there a newer version, and a backup before you take it (#151, the CLI part).

The logic lives here, as functions that take plain arguments and return data, so a GUI can run the same check on
startup (#152). The commands (`garden upgrade check`, `garden upgrade backup`) only print what these return.

Where newer versions come from depends on how garden was installed (install_kind):
- a git checkout: the tags of its `origin` remote, newer than the tag it's on;
- a release or a package: not checked yet (#151 Q2); check() says so and where to look.

A check never blocks and never fails for want of a network (rule 9): with no answer within the timeout, it says it
couldn't check. Assumptions taken while #151's questions are open are recorded on the ticket.
"""
import os
import re
import subprocess
import tarfile
import time
import urllib.parse
import urllib.request

from . import dataops, db, version
from .db import GardenError

CODE_ROOT = version._ROOT
TIMEOUT_SECONDS = 3                     # #151 Q1: one short request, then "couldn't check"
SOURCE_VARIABLE = "GARDEN_UPGRADE_SOURCE"
RELEASES_PAGE = "https://github.com/hesco/garden_plan/releases"
VERSION_TAG = re.compile(r"^v?(\d+(?:\.\d+)*)$")

# What `garden upgrade backup` leaves out of the text archive: earlier backups, built outputs and caches, and the
# database itself, which is copied on its own.
NOT_IN_TEXT_BACKUP = ("local/backup", "local/out", "local/calculated", "zones", "__pycache__")


def install_kind(code_root=CODE_ROOT):
    """'git' for a checkout (a .git folder, or a worktree's .git file), 'package' for a Debian package, else
    'release' (a copy installed from a release or with pip)."""
    if os.path.exists(os.path.join(code_root, ".git")):
        return "git"
    if code_root.startswith(("/usr/lib/", "/usr/share/")):
        return "package"
    return "release"


def version_key(tag):
    """(0, 52, 0) for '0.52.0' or 'v0.52.0'; None for a tag that isn't a version."""
    match = VERSION_TAG.match(tag.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def current_version(described=None):
    """The release tag this copy is on or past: '0.52.0' for '0.52.0', '0.52.0-3-gabc1234' or '0.52.0-dirty'."""
    described = version.describe() if described is None else described
    return re.sub(r"(-\d+-g[0-9a-f]+)?(-dirty)?$", "", described)


def default_source(code_root=CODE_ROOT):
    """Where a git checkout looks for newer tags: GARDEN_UPGRADE_SOURCE, else its origin remote's URL."""
    if os.environ.get(SOURCE_VARIABLE):
        return os.environ[SOURCE_VARIABLE]
    try:
        remote = subprocess.run(["git", "-C", code_root, "remote", "get-url", "origin"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return remote.stdout.strip() if remote.returncode == 0 and remote.stdout.strip() else None


def reachable(source, timeout=TIMEOUT_SECONDS):
    """Whether the place newer versions come from answers, within the timeout. A local repository is always
    reachable; for a web address, one HTTPS request to its host (#151 Q1: ping is often blocked, and says nothing
    about whether that host answers)."""
    if source is None:
        return False
    if os.path.exists(source):
        return True
    host = urllib.parse.urlparse(source if "://" in source else "https://" + source.split("@")[-1].replace(":", "/", 1)).hostname
    if not host:
        return False
    try:
        request = urllib.request.Request("https://%s/" % host, method="HEAD")
        urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError:
        return True                     # the host answered, if only to refuse a bare HEAD
    except (OSError, ValueError):
        return False
    return True


def remote_versions(source, timeout=TIMEOUT_SECONDS):
    """The version tags at source, oldest first, or None when they couldn't be read in time."""
    try:
        listing = subprocess.run(["git", "ls-remote", "--tags", "--refs", source], capture_output=True, text=True,
                                 timeout=max(timeout * 5, 10), env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    if listing.returncode != 0:
        return None
    tags = [line.split("refs/tags/", 1)[1] for line in listing.stdout.splitlines() if "refs/tags/" in line]
    versions = [tag for tag in tags if version_key(tag)]
    return sorted(versions, key=version_key)


def check(all_versions=False, source=None, code_root=CODE_ROOT, described=None, timeout=TIMEOUT_SECONDS):
    """Is there a newer version? Returns a dict: kind, current, source, checked (False when it couldn't check),
    newer (newest last; every newer one with all_versions, else only the newest), latest, and note (why it couldn't
    check, or where to look)."""
    kind = install_kind(code_root)
    current = current_version(described)
    result = {"kind": kind, "current": current, "source": None, "checked": False, "newer": [], "latest": None,
              "note": ""}
    if kind != "git":
        result["note"] = ("garden was installed as a %s; checking those for upgrades comes later (#151). Newer "
                          "releases: %s" % (kind, RELEASES_PAGE))
        return result

    result["source"] = source or default_source(code_root)
    if result["source"] is None:
        result["note"] = "this checkout has no origin remote to check; set %s" % SOURCE_VARIABLE
        return result
    if not reachable(result["source"], timeout):
        result["note"] = "no answer from %s within %d s: couldn't check" % (result["source"], timeout)
        return result

    versions = remote_versions(result["source"], timeout)
    if versions is None:
        result["note"] = "couldn't read the tags at %s" % result["source"]
        return result

    result["checked"] = True
    current_key = version_key(current)
    newer = [tag for tag in versions if current_key is None or version_key(tag) > current_key]
    result["latest"] = newer[-1] if newer else None
    result["newer"] = newer if all_versions else newer[-1:]
    return result


def backup(root):
    """A copy of the database and an archive of the garden's text, under data/local/backup/, before an upgrade.
    Returns {"database": path or None, "text": path, "stale_text": [paths]}: stale_text lists text files behind the
    database (the database copy has those changes; `garden data dump` first puts them in the text too)."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise GardenError("no data folder at %s" % root)

    database_copy = db.backup(db.db_path(root), root, "before-upgrade")
    stale = dataops.stale_text(root) if database_copy else []

    backup_folder = os.path.join(root, "local", "backup")
    os.makedirs(backup_folder, exist_ok=True)
    archive = os.path.join(backup_folder, "text.%s.before-upgrade.tar.gz" % time.strftime("%Y%m%d-%H%M%S"))
    with tarfile.open(archive, "w:gz") as text_archive:
        text_archive.add(root, arcname="data", filter=lambda member: _in_text_backup(member, root))
    return {"database": database_copy, "text": archive, "stale_text": stale}


def _in_text_backup(member, root):
    """tarfile filter: the garden's text, without what NOT_IN_TEXT_BACKUP names or the database files."""
    relative = member.name.split("/", 1)[1] if "/" in member.name else ""
    if any(relative == skipped or relative.startswith(skipped + "/") for skipped in NOT_IN_TEXT_BACKUP):
        return None
    if os.path.basename(relative).startswith(os.path.basename(db.db_path(root))):
        return None
    return member
