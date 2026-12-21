"""Taking a newer (or older) version of garden: download it, install it, and bring the garden along (#151 step 4).

`garden upgrade install` runs these steps, each its own function so the GUI can run them too (#25):

1. plan: which version, which way (an upgrade or a downgrade), and whether this copy of garden may be moved at all.
   A git checkout with local changes, or on a branch other than the default one, is a developer's: it is left alone,
   with a git recipe to keep the changes and get clean (#151 Q5). A Debian package is apt's to upgrade.
2. backup (garden upgrade backup, step 3), then a snapshot of the shared data this version shipped.
3. the code: a checkout moves to the version's tag; a tarball install unpacks the release beside itself and swaps.
4. the garden, by the NEW code, in fresh processes (this process still holds the old code in memory):
   - an upgrade: `data migrate`, `data dump`, `upgrade refresh-shared` (the project's changes between the two
     versions, applied to the garden's shared data; rows the gardener changed are left alone and listed: rule 4,
     #151 Q3, #149 Q2), `data load`, `doctor`;
   - a downgrade: a database can't be migrated backwards, so the garden's text (dumped before the switch) is loaded
     into a fresh database by the older code, then `doctor`. If that fails, the backups made with the older schema
     are named (#151 Q4).

Downloads are verified against the release's SHA256SUMS when it publishes one (#151 Q7); an unverified download is
said to be one, and install asks before using it.
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from . import db, paths, schema, shared_patch, textio, upgrade
from .db import GardenError

DEFAULT_BRANCH = "master"
DOWNLOADS = os.path.join("garden", "downloads")             # under the cache folder (~/.cache/garden/downloads)
RELEASE_ASSET = "garden_plan-%s.tar.gz"          # named for the package, garden-plan, as pip names its tarballs (#220)
CHECKSUMS_ASSET = "SHA256SUMS"


# ------------------------------------------------------------------ the checkout's state (#151 Q5)
def git_output(code_root, *arguments):
    """git's output in the checkout, stripped; "" when git fails."""
    try:
        result = subprocess.run(["git", "-C", code_root] + list(arguments), capture_output=True, text=True,
                                timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def checkout_state(code_root):
    """{"changes": [lines of git status], "branch": name or None (detached), "tag": the version tag HEAD is at, or
    None, "movable": bool, "why": the reason it isn't}. Movable: no local changes, and either on the default branch
    or detached at a version tag (where install leaves it)."""
    changes = [line for line in git_output(code_root, "status", "--porcelain").splitlines() if line.strip()]
    branch = git_output(code_root, "symbolic-ref", "-q", "--short", "HEAD") or None
    tag = git_output(code_root, "describe", "--tags", "--exact-match", "HEAD") or None
    state = {"changes": changes, "branch": branch, "tag": tag, "movable": True, "why": ""}
    if changes:
        state.update(movable=False, why="the checkout has %d local change(s)" % len(changes))
    elif branch and branch != DEFAULT_BRANCH:
        state.update(movable=False, why="the checkout is on branch %s, not %s" % (branch, DEFAULT_BRANCH))
    elif branch is None and not (tag and upgrade.parse_tag(tag)):
        state.update(movable=False, why="the checkout is detached at a commit that isn't a version tag")
    return state


def keep_changes_recipe(code_root, state, target):
    """The git commands that keep a developer's work and leave the checkout where install can move it (#151 Q5)."""
    lines = ["cd %s" % code_root]
    if state["changes"]:
        lines += ["git stash push -u -m 'before garden %s'    # keep the changes aside (git stash pop brings them back)"
                  % target,
                  "#   or, to share them: git diff > ~/garden-local-changes.patch, and attach it to an issue or PR",
                  "#   (https://github.com/%s/issues/new; docs/CONTRIBUTING.md says how)" % upgrade.PROJECT]
    if state["branch"] and state["branch"] != DEFAULT_BRANCH:
        lines += ["git switch %s                         # your branch %s stays as it is"
                  % (DEFAULT_BRANCH, state["branch"])]
    elif state["branch"] is None and not state["tag"]:
        lines += ["git switch %s" % DEFAULT_BRANCH]
    lines += ["garden upgrade install --version %s" % target]
    return lines


# ------------------------------------------------------------------ which version, and which way
def plan(version=None, source=None, channel=upgrade.DEFAULT_CHANNEL, code_root=upgrade.CODE_ROOT, described=None):
    """What `install` would do. A dict: kind, current, target, direction ("upgrade", "downgrade" or "none"),
    source, state (a checkout's), movable, why, recipe (lines), note."""
    found = upgrade.check(all_versions=True, source=source, channel="all" if version else channel, notes=False,
                          code_root=code_root, described=described)
    result = {"kind": found["kind"], "current": found["current"], "source": found["source"], "target": None,
              "direction": "none", "state": None, "movable": False, "why": "", "recipe": [], "note": found["note"]}
    if found["kind"] == "package":
        result["why"] = "garden was installed as a Debian package: `sudo apt upgrade garden` takes newer ones (#38)"
        return result
    if not found["checked"]:
        result["why"] = found["note"] or "couldn't reach %s" % found["source"]
        return result

    versions = all_versions(found, code_root)
    if version:
        if version not in versions:
            result["why"] = "no version %s at %s" % (version, found["source"])
            return result
        result["target"] = version
    else:
        result["target"] = found["latest"]
        if not result["target"]:
            result["why"] = "you have the latest version (%s)" % found["current"]
            return result

    result["direction"] = direction(found["current"], result["target"])
    if result["direction"] == "none":
        result["why"] = "garden %s is the version you run" % result["target"]
        return result

    result["movable"] = True
    if found["kind"] == "git":
        result["state"] = checkout_state(code_root)
        if not result["state"]["movable"]:
            result.update(movable=False, why=result["state"]["why"],
                          recipe=keep_changes_recipe(code_root, result["state"], result["target"]))
    return result


def all_versions(found, code_root):
    """Every version tag at the source, oldest first (the check lists only newer ones; a downgrade needs the rest)."""
    repository = upgrade.github_repository(found["source"])
    if found["kind"] == "tarball" and repository and not os.path.exists(found["source"]):
        return upgrade.release_versions(repository) or []
    return upgrade.tag_versions(found["source"]) or []


def direction(current, target):
    """"upgrade", "downgrade" or "none", comparing version tags."""
    current_key, target_key = upgrade.version_key(current), upgrade.version_key(target)
    if current_key is None or target_key > current_key:
        return "upgrade"
    return "downgrade" if target_key < current_key else "none"


# ------------------------------------------------------------------ download
def cache_folder():
    return os.path.join(paths._xdg("XDG_CACHE_HOME", ".cache"), DOWNLOADS)


def download(target, kind, source, code_root=upgrade.CODE_ROOT, fetch=None):
    """Get version `target` without installing it. A checkout fetches the tag; a tarball install downloads the release
    archive into ~/.cache/garden/downloads and checks it against the release's SHA256SUMS. Returns {"kind", "where",
    "verified": True/False/None (nothing to verify, as for a git tag), "note"}."""
    if kind == "git":
        fetched = subprocess.run(["git", "-C", code_root, "fetch", "--quiet", source,
                                  "refs/tags/%s:refs/tags/%s" % (target, target)],
                                 capture_output=True, text=True, timeout=300)
        if fetched.returncode != 0:
            raise GardenError("couldn't fetch %s from %s: %s" % (target, source, fetched.stderr.strip()))
        return {"kind": kind, "where": "tag %s in %s" % (target, code_root), "verified": None, "note": ""}
    if kind == "package":
        raise GardenError("garden was installed as a Debian package: apt downloads its upgrades (#38)")

    fetch = fetch or fetch_bytes
    base = release_base(source, target)
    archive_name = RELEASE_ASSET % target
    folder = cache_folder()
    os.makedirs(folder, exist_ok=True)
    archive = os.path.join(folder, archive_name)
    with open(archive, "wb") as archive_file:
        archive_file.write(fetch(base + "/" + archive_name))
    checksums = None
    try:
        checksums = fetch(base + "/" + CHECKSUMS_ASSET).decode("utf-8", "replace")
    except (OSError, GardenError):
        pass
    verified, note = verify(archive, archive_name, checksums)
    if verified is False:
        os.remove(archive)
        raise GardenError(note)
    return {"kind": kind, "where": archive, "verified": verified, "note": note}


def release_base(source, target):
    """Where a release's files are: a local folder (tests, mirrors) as is; GitHub's release download URL otherwise."""
    if os.path.isdir(source):
        return os.path.abspath(source)
    repository = upgrade.github_repository(source) or upgrade.PROJECT
    return "https://github.com/%s/releases/download/%s" % (repository, target)


def fetch_bytes(url):
    """One file, from a URL or a local path."""
    if os.path.exists(url):
        with open(url, "rb") as local_file:
            return local_file.read()
    request = urllib.request.Request(url, headers={"User-Agent": upgrade.USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except OSError as problem:
        raise GardenError("couldn't download %s: %s" % (url, problem))


def sha256_of(path):
    with open(path, "rb") as release_file:
        return hashlib.sha256(release_file.read()).hexdigest()


def verify(path, name, checksums):
    """(True, note) when SHA256SUMS lists the file with this digest; (False, why) when it lists another; (None, note)
    when there is no SHA256SUMS to check against (#151 Q7: the package build publishes one)."""
    if not checksums:
        return None, "no SHA256SUMS published with this release: the download can't be verified"
    digest = sha256_of(path)
    for line in checksums.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == name:
            if parts[0].lower() == digest:
                return True, "verified against SHA256SUMS"
            return False, "%s doesn't match its SHA256SUMS entry: not used" % name
    return None, "SHA256SUMS doesn't list %s: the download can't be verified" % name


# ------------------------------------------------------------------ the shared data, before and after (#151 Q3)
def shared_files(data_folder):
    """The shipped shared-data files, relative to the data folder: the shared tables and crop_reference.json."""
    files = [os.path.relpath(textio.table_path(name, data_folder), data_folder) for name in shared_patch.shared_tables()]
    return files + [shared_patch.REFERENCE_FILE]


def snapshot_shipped(code_root, into=None):
    """A copy of the shared data this version of garden ships, for `refresh-shared` to compare the next one with."""
    shipped = os.path.join(code_root, "data")
    into = into or tempfile.mkdtemp(prefix="garden-shipped-")
    for relative in shared_files(shipped):
        source = os.path.join(shipped, relative)
        if os.path.exists(source):
            os.makedirs(os.path.dirname(os.path.join(into, relative)), exist_ok=True)
            shutil.copy2(source, os.path.join(into, relative))
    return into


def shipped_changes(old_shipped, new_shipped):
    """The project's changes to the shared data between two versions, as a shared-data patch (#71's format)."""
    tables = {}
    for name in shared_patch.shared_tables():
        changes = shared_patch.table_changes(name, shared_patch.rows_from_text(name, new_shipped),
                                             shared_patch.rows_from_text(name, old_shipped))
        if any(changes.values()):
            tables[name] = changes
    reference = shared_patch.reference_changes(
        shared_patch.read_json(os.path.join(new_shipped, shared_patch.REFERENCE_FILE)),
        shared_patch.read_json(os.path.join(old_shipped, shared_patch.REFERENCE_FILE)))
    return {"format": shared_patch.PATCH_FORMAT, "schema_version": schema.SCHEMA_VERSION, "tables": tables,
            "crop_reference": reference if any(reference.values()) else {}}


def refresh_shared(data_folder, old_shipped, new_shipped=None, dry_run=False):
    """Bring the project's newer shared data into this garden's text. Rows the gardener changed are conflicts: left
    alone and listed (rule 4). Returns {"applied": {table: n}, "conflicts": [text], "summary": {table: counts}}."""
    new_shipped = new_shipped or paths.shipped_data()
    patch = shipped_changes(old_shipped, new_shipped)
    result = shared_patch.apply_patch(patch, data_folder, dry_run=dry_run)
    result["summary"] = shared_patch.patch_summary(patch)
    return result


# ------------------------------------------------------------------ switching the code
def switch_checkout(code_root, target):
    """Move a (clean) checkout to the version's tag, detached: exactly that version, and the default branch stays
    where it was."""
    moved = subprocess.run(["git", "-C", code_root, "-c", "advice.detachedHead=false", "checkout", "--quiet",
                            "refs/tags/%s" % target], capture_output=True, text=True, timeout=300)
    if moved.returncode != 0:
        raise GardenError("git couldn't check out %s: %s" % (target, moved.stderr.strip()))


def switch_tarball(code_root, archive):
    """Unpack the release beside this install and swap: the old copy stays as <folder>.previous until the next one."""
    parent = os.path.dirname(os.path.abspath(code_root))
    unpacked = tempfile.mkdtemp(prefix=".garden-new-", dir=parent)
    with tarfile.open(archive) as release:
        release.extractall(unpacked, filter="data")
    entries = os.listdir(unpacked)
    top = os.path.join(unpacked, entries[0]) if len(entries) == 1 and os.path.isdir(
        os.path.join(unpacked, entries[0])) else unpacked
    if not os.path.isdir(os.path.join(top, "garden")):
        shutil.rmtree(unpacked)
        raise GardenError("%s doesn't hold a garden release (no garden/ folder)" % archive)
    previous = code_root.rstrip(os.sep) + ".previous"
    if os.path.exists(previous):
        shutil.rmtree(previous)
    os.rename(code_root, previous)
    os.rename(top, code_root)
    if top != unpacked:
        shutil.rmtree(unpacked, ignore_errors=True)
    return previous


# ------------------------------------------------------------------ the garden, by the new code
def new_garden_command(code_root, data_folder, *arguments):
    """Run `garden ARGUMENTS` with the code now in code_root, in a fresh process. Returns (exit status, output)."""
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [code_root] + [entry for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep) if entry]))
    finished = subprocess.run([sys.executable, "-m", "garden", "--data-dir", data_folder] + list(arguments),
                              capture_output=True, text=True, env=environment, cwd=code_root, timeout=1800)
    return finished.returncode, (finished.stdout + finished.stderr).strip()


def upgrade_steps(snapshot):
    """The new code's steps after an upgrade, as (name, garden arguments)."""
    return [("migrate the database", ["data", "migrate"]),
            ("write the database out as text", ["data", "dump"]),
            ("bring in the project's newer shared data", ["-y", "upgrade", "refresh-shared", "--since", snapshot]),
            ("load the text into the database", ["-y", "data", "load"]),
            ("check the installation", ["doctor", "--quick"])]


def downgrade_steps():
    """The older code's steps after a downgrade: a fresh database from the text, then doctor."""
    return [("load the text into a fresh database (an older schema)", ["-y", "data", "load"]),
            ("check the installation", ["doctor", "--quick"])]


def backups_with_schema(data_folder, schema_version, backup_folder=None):
    """This garden's backup files made with the given schema: what to restore if a downgrade's load fails."""
    garden = upgrade.garden_name(data_folder)
    return [entry["path"] for entry in upgrade.list_backups(backup_folder, garden)
            if entry["schema"] == schema_version and entry["kind"] == "sqlite"]


def recovery(data_folder, planned, saved, code_root=upgrade.CODE_ROOT, backup_folder=None):
    """How to get back after an install failed partway: the backup just made, and (a downgrade) the backups made with
    the older version's schema, newest first, any of which the older code can open."""
    older_backups = []
    if planned["direction"] == "downgrade":
        _status, output = new_garden_command(code_root, data_folder, "data", "schema")
        older_backups = backups_with_schema(data_folder, schema_number(output), backup_folder)[:5]

    return {"backup": saved["database"] or saved["text"],
            "database": db.db_path(data_folder),
            "direction": planned["direction"],
            "target": planned["target"],
            "older_backups": older_backups,
            "current": planned["current"],
            "go_back": "garden upgrade install --version %s" % planned["current"]}


def schema_number(output):
    """The schema version in `garden data schema`'s output (its first number), or -1."""
    found = re.search(r"(\d+)", output or "")
    return int(found.group(1)) if found else -1


NOTHING_TO_DO = re.compile(r"Nothing to (migrate|do)|Schema is current", re.I)
