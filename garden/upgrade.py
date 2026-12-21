"""Upgrading garden: is there a newer version, and a backup before you take it (#151, the CLI part).

The logic lives here, as functions that take plain arguments and return data, so a GUI can run the same check on
startup (#152). The commands (`garden upgrade check`, `garden upgrade backup`) and `garden doctor` only print what
these return.

Where newer versions come from depends on how garden was installed (install_kind, #151 Q2):
- a git checkout: the version tags of its `origin` remote;
- a tarball (anything not a checkout or a package): the project's releases on GitHub;
- a Debian package: reported only, until garden is in an apt repository (#38).

A check never blocks and never fails for want of a network (rule 9): it first asks GitHub's API whether it's up
(`/rate_limit`, which doesn't count against the API's rate limit, #151 Q1), and with no answer within the timeout it
says it couldn't check. Which versions count is the channel (#151 Q9); each newer version comes with its release notes,
a link to the diff against the version before it, and its pull requests (#151 Q6). The last answer is cached, so
`garden doctor` can always say whether an upgrade is waiting, checking again only as often as
`upgrade.check_frequency` says (#151 Q8).
"""
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

from . import dataops, db, version
from .db import GardenError

CODE_ROOT = version._ROOT
TIMEOUT_SECONDS = 3                     # #151 Q1: one short request, then "couldn't check"
SOURCE_VARIABLE = "GARDEN_UPGRADE_SOURCE"
PROJECT = "hesco/garden_plan"
PROJECT_URL = "https://github.com/" + PROJECT
RELEASES_PAGE = PROJECT_URL + "/releases"
GITHUB_API = "https://api.github.com"
GITHUB_STATUS = "https://www.githubstatus.com/api/v2/status.json"
USER_AGENT = "garden-upgrade-check (+%s)" % PROJECT_URL    # says who it is (rule 7)

# A version tag: 0.53.0, v0.53.0, a pre-release 0.53.0-rc1, 0.53.0-beta.2, 0.53.0-alpha1, or a release candidate of
# one, 0.76.0-alpha-rc01, 0.76.0-beta2-rc1 (the candidate comes before the pre-release it's a candidate for: #216).
VERSION_TAG = re.compile(r"^v?(?P<numbers>\d+(?:\.\d+)*)"
                         r"(?:-(?P<stage>rc|beta|alpha)\.?(?P<number>\d*)(?:-rc\.?(?P<candidate>\d+))?)?$")
STAGE_RANK = {"alpha": 0, "beta": 1, "rc": 2, "release": 3}  # a release sorts after its own pre-releases

# #151 Q9: each channel offers its own stage and every stage more stable than it.
CHANNELS = {"stable": {"release"}, "rc": {"release", "rc"}, "beta": {"release", "rc", "beta"},
            "alpha": {"release", "rc", "beta", "alpha"}, "all": None}
DEFAULT_CHANNEL = "stable"

# #151 Q8: how often `garden doctor` checks again; `garden upgrade check` always checks.
FREQUENCIES = {"manually": None, "never": None, "daily": 1, "weekly": 7, "monthly": 30}
DEFAULT_FREQUENCY = "daily"

# What `garden upgrade backup` leaves out of the text archive: earlier backups, built outputs and caches, and the
# database itself, which is copied on its own.
NOT_IN_TEXT_BACKUP = ("local/backup", "local/out", "local/calculated", "zones", "__pycache__")


# ------------------------------------------------------------------ versions and channels
def parse_tag(tag):
    """{'numbers': (0, 53, 0), 'stage': 'rc', 'number': 1, 'candidate': None} for '0.53.0-rc1'; for
    '0.76.0-alpha-rc01', stage 'alpha', number 0, candidate 1. None for a tag that isn't a version."""
    match = VERSION_TAG.match(tag.strip())
    if not match:
        return None
    return {"numbers": tuple(int(part) for part in match.group("numbers").split(".")),
            "stage": match.group("stage") or "release",
            "number": int(match.group("number") or 0),
            "candidate": int(match.group("candidate")) if match.group("candidate") else None}


def version_key(tag):
    """A sort key: numbers, then stage (alpha < beta < rc < release), then the pre-release's number, then its release
    candidates before it: 0.76.0-alpha-rc01 < -alpha-rc02 < -alpha < -alpha1-rc1 < -alpha1 < -beta < 0.76.0. None
    for a tag that isn't a version."""
    parsed = parse_tag(tag)
    if parsed is None:
        return None
    candidate = parsed["candidate"]
    return parsed["numbers"] + (STAGE_RANK[parsed["stage"]], parsed["number"], 0 if candidate else 1, candidate or 0)


def in_channel(tag, channel):
    """Whether a version tag counts on this channel: stable offers releases only; all, every version tag."""
    parsed = parse_tag(tag)
    if parsed is None:
        return False
    stages = CHANNELS.get(channel, CHANNELS[DEFAULT_CHANNEL])
    return stages is None or parsed["stage"] in stages


def current_version(described=None):
    """The version tag this copy is on or past: '0.52.0' for '0.52.0', '0.52.0-3-gabc1234' or '0.52.0-dirty'."""
    described = version.describe() if described is None else described
    return re.sub(r"(-\d+-g[0-9a-f]+)?(-dirty)?$", "", described)


# ------------------------------------------------------------------ how garden was installed
def install_kind(code_root=CODE_ROOT):
    """'git' for a checkout (a .git folder, or a worktree's .git file); 'package' when the system's package manager
    owns garden's files (dpkg on Debian); else 'tarball', the fallback (#151 Q2)."""
    if os.path.exists(os.path.join(code_root, ".git")):
        return "git"
    if owned_by_package(os.path.join(code_root, "garden", "__init__.py")):
        return "package"
    return "tarball"


def owned_by_package(path):
    """True when dpkg says a package installed this file. Other systems' package managers come with packaging (#38)."""
    if not shutil.which("dpkg"):
        return False
    try:
        owner = subprocess.run(["dpkg", "-S", path], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return owner.returncode == 0


def default_source(kind, code_root=CODE_ROOT):
    """Where newer versions are looked for: GARDEN_UPGRADE_SOURCE; for a checkout, its origin remote; else GitHub."""
    if os.environ.get(SOURCE_VARIABLE):
        return os.environ[SOURCE_VARIABLE]
    if kind != "git":
        return PROJECT_URL
    try:
        remote = subprocess.run(["git", "-C", code_root, "remote", "get-url", "origin"],
                                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return remote.stdout.strip() if remote.returncode == 0 and remote.stdout.strip() else None


def github_repository(source):
    """'hesco/garden_plan' for any form of a GitHub URL (https or git@); None for anything else."""
    if not source:
        return None
    match = re.match(r"^(?:https?://|git@|ssh://git@)github\.com[/:]([^/]+)/([^/]+?)(?:\.git)?/?$", source)
    return "%s/%s" % match.groups() if match else None


# ------------------------------------------------------------------ talking to the source
def get_json(url, timeout):
    """GET url and decode its JSON; None on any failure (no network, an error status, a slow answer)."""
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            return json.load(answer)
    except (OSError, ValueError, urllib.error.URLError):
        return None


def reachable(source, timeout=TIMEOUT_SECONDS):
    """(answers, detail). A local repository answers if it exists. GitHub: its API's /rate_limit, which is cheap and
    doesn't count against the rate limit; when that fails, githubstatus.com may say why. Any other host: one HTTPS
    request (#151 Q1: ping is often blocked, and says nothing about whether the host serves requests)."""
    if source is None:
        return False, "no source to check"
    if os.path.exists(source):
        return True, ""
    if github_repository(source):
        if get_json(GITHUB_API + "/rate_limit", timeout) is not None:
            return True, ""
        status = get_json(GITHUB_STATUS, timeout)
        reported = status.get("status", {}).get("description") if isinstance(status, dict) else None
        return False, "GitHub didn't answer within %g s%s" % (timeout, "; githubstatus.com says: %s" % reported
                                                                       if reported else "")
    host = urllib.parse.urlparse(source).hostname
    if not host:
        return False, "%s is neither a folder nor a web address" % source
    try:
        urllib.request.urlopen(urllib.request.Request("https://%s/" % host, method="HEAD",
                                                      headers={"User-Agent": USER_AGENT}), timeout=timeout)
    except urllib.error.HTTPError:
        return True, ""                 # the host answered, if only to refuse a bare HEAD
    except (OSError, ValueError):
        return False, "no answer from %s within %g s" % (host, timeout)
    return True, ""


def git(*arguments, timeout=TIMEOUT_SECONDS):
    """Run git; its output, or None when it fails or takes too long."""
    try:
        run = subprocess.run(["git", *arguments], capture_output=True, text=True, timeout=max(timeout * 5, 10),
                             env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return run.stdout if run.returncode == 0 else None


def tag_versions(source, timeout=TIMEOUT_SECONDS):
    """The version tags at a git source (a folder or a URL), oldest first; None when they couldn't be read."""
    listing = git("ls-remote", "--tags", "--refs", source, timeout=timeout)
    if listing is None:
        return None
    tags = [line.split("refs/tags/", 1)[1] for line in listing.splitlines() if "refs/tags/" in line]
    return sorted((tag for tag in tags if version_key(tag)), key=version_key)


def release_versions(repository, timeout=TIMEOUT_SECONDS):
    """The versions published as GitHub releases (drafts left out), oldest first; None when they couldn't be read."""
    releases = get_json("%s/repos/%s/releases?per_page=100" % (GITHUB_API, repository), timeout)
    if not isinstance(releases, list):
        return None
    tags = [release.get("tag_name", "") for release in releases if not release.get("draft")]
    return sorted((tag for tag in tags if version_key(tag)), key=version_key)


# ------------------------------------------------------------------ release notes (#151 Q6)
MERGED_PULL = re.compile(r"^Merge pull request #(\d+) from \S+\s*\n\s*\n?(.*)", re.S)


def release_notes(source, tag, previous, timeout=TIMEOUT_SECONDS):
    """What changed in tag since previous: {'version', 'notes', 'diff_url', 'pulls': [{'number', 'title', 'url'}]}.
    From a GitHub source, the release's notes and the merged pull requests between the two tags (the compare API);
    from a local repository, the tag's own message and its merge commits. Anything it can't read is left empty."""
    repository = github_repository(source)
    entry = {"version": tag, "notes": "", "diff_url": None, "pulls": []}
    if repository and previous:
        entry["diff_url"] = "https://github.com/%s/compare/%s...%s" % (repository, previous, tag)

    if os.path.exists(source):
        entry["notes"] = (git("-C", source, "tag", "-l", "--format=%(contents)", tag, timeout=timeout) or "").strip()
        span = "%s..%s" % (previous, tag) if previous else tag
        merges = git("-C", source, "log", "--merges", "--format=%B%x00", span, timeout=timeout) or ""
        messages = [message.strip() for message in merges.split("\x00") if message.strip()]
    elif repository:
        release = get_json("%s/repos/%s/releases/tags/%s" % (GITHUB_API, repository, tag), timeout)
        entry["notes"] = (release.get("body") or "").strip() if isinstance(release, dict) else ""
        compared = get_json("%s/repos/%s/compare/%s...%s" % (GITHUB_API, repository, previous, tag), timeout) \
            if previous else None
        commits = compared.get("commits", []) if isinstance(compared, dict) else []
        messages = [commit.get("commit", {}).get("message", "") for commit in commits]
    else:
        messages = []

    for message in messages:
        merged = MERGED_PULL.match(message)
        if merged:
            number = int(merged.group(1))
            title = merged.group(2).strip().splitlines()[0] if merged.group(2).strip() else ""
            url = "https://github.com/%s/pull/%d" % (repository, number) if repository else None
            entry["pulls"].append({"number": number, "title": title, "url": url})
    entry["pulls"].sort(key=lambda pull: pull["number"])
    return entry


# ------------------------------------------------------------------ the check
def check(all_versions=False, source=None, channel=DEFAULT_CHANNEL, notes=True, code_root=CODE_ROOT, described=None,
          timeout=TIMEOUT_SECONDS):
    """Is there a newer version? A dict: kind, current, source, channel, checked (False when it couldn't check),
    newer (newest last: every newer one with all_versions, else only the newest), latest, notes (one entry per
    version in newer, see release_notes), note (why it couldn't check, or what to do instead), checked_at."""
    kind = install_kind(code_root)
    current = current_version(described)
    result = {"kind": kind, "current": current, "source": None, "channel": channel, "checked": False, "newer": [],
              "latest": None, "notes": [], "note": "", "checked_at": datetime.datetime.now().isoformat(timespec="seconds")}
    if kind == "package":
        result["note"] = ("garden was installed as a Debian package: your package manager offers its upgrades once "
                          "garden is in an apt repository (#38). Newer releases: %s" % RELEASES_PAGE)
        return result

    result["source"] = source or default_source(kind, code_root)
    if result["source"] is None:
        result["note"] = "this checkout has no origin remote to check; set %s" % SOURCE_VARIABLE
        return result
    answers, detail = reachable(result["source"], timeout)
    if not answers:
        result["note"] = "%s: couldn't check" % detail
        return result

    repository = github_repository(result["source"])
    if kind == "tarball" and repository and not os.path.exists(result["source"]):
        versions = release_versions(repository, timeout)
    else:
        versions = tag_versions(result["source"], timeout)
    if versions is None:
        result["note"] = "couldn't read the versions at %s" % result["source"]
        return result

    result["checked"] = True
    current_key = version_key(current)
    offered = [tag for tag in versions if in_channel(tag, channel)]
    newer = [tag for tag in offered if current_key is None or version_key(tag) > current_key]
    result["latest"] = newer[-1] if newer else None
    result["newer"] = newer if all_versions else newer[-1:]
    if notes:
        for tag in result["newer"]:
            position = offered.index(tag)
            previous = offered[position - 1] if position else None
            result["notes"].append(release_notes(result["source"], tag, previous, timeout))
    return result


# ------------------------------------------------------------------ the cached answer, for garden doctor (#151 Q8)
def cache_path():
    """The last check's answer, per user: $XDG_CACHE_HOME/garden/upgrade-check.json (~/.cache/garden/...)."""
    cache_home = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(cache_home, "garden", "upgrade-check.json")


def save_answer(found, path=None):
    """Keep a check's answer for `garden doctor`; an answer that couldn't check keeps the last good one."""
    if not found.get("checked"):
        return
    path = path or cache_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kept = {key: found[key] for key in ("current", "source", "channel", "latest", "checked_at")}
    with open(path, "w", encoding="utf-8") as cache:
        json.dump(kept, cache, indent=1)


def last_answer(path=None):
    try:
        with open(path or cache_path(), encoding="utf-8") as cache:
            return json.load(cache)
    except (OSError, ValueError):
        return None


def answers_the_same_question(last, channel, source):
    """Whether a cached answer was for this channel (and this source, when one is named)."""
    if last.get("channel", DEFAULT_CHANNEL) != channel:
        return False
    return source is None or last.get("source") == source


def due(frequency, last, now=None):
    """Whether it's time to check again: never for 'manually' and 'never'; else when the last answer is older than
    the frequency's days, or there is none."""
    days = FREQUENCIES.get(frequency, FREQUENCIES[DEFAULT_FREQUENCY])
    if days is None:
        return False
    if not last or not last.get("checked_at"):
        return True
    now = now or datetime.datetime.now()
    try:
        checked_at = datetime.datetime.fromisoformat(last["checked_at"])
    except ValueError:
        return True
    return now - checked_at >= datetime.timedelta(days=days)


def pending(frequency=DEFAULT_FREQUENCY, channel=DEFAULT_CHANNEL, source=None, described=None, may_check=True,
            timeout=TIMEOUT_SECONDS):
    """For `garden doctor`: {'latest', 'current', 'checked_at', 'checked_now', 'note'}. Checks again when it's due and
    may_check (doctor --quick doesn't), else answers from the cache: a pending upgrade is always reported (#151 Q8)."""
    current = current_version(described)
    last = last_answer()
    if last and not answers_the_same_question(last, channel, source):
        last = None                     # a check on another channel or source says nothing about this one
    checked_now = False
    note = ""
    if may_check and due(frequency, last):
        found = check(source=source, channel=channel, notes=False, described=described, timeout=timeout)
        if found["checked"]:
            save_answer(found)
            last = last_answer()
            checked_now = True
        else:
            note = found["note"]
    latest = last.get("latest") if last else None
    if latest and version_key(current) is not None and version_key(latest) <= version_key(current):
        latest = None                   # the cached answer predates an upgrade already taken
    return {"latest": latest, "current": current, "checked_at": last.get("checked_at") if last else None,
            "checked_now": checked_now, "note": note}


# ------------------------------------------------------------------ backups (#151 step 3, Q4)
DEFAULT_BACKUP_DIR = "~/.backups/garden"
# garden.<garden>.v<version>.schema<N>.<YYYYmmdd-HHMMSS>.<reason>.sqlite / .text.tar.gz, in <backup_dir>/<YYYY>/<MM>/
BACKUP_NAME = re.compile(r"^garden\.(?P<garden>[^.]+)\.v(?P<version>[^/]+?)\.schema(?P<schema>\d+)\."
                         r"(?P<stamp>\d{8}-\d{6}(?:-\d+)?)\.(?P<reason>[a-z-]+)\.(?P<kind>sqlite|text\.tar\.gz)$")
YEAR_FOLDER = re.compile(r"^\d{4}$")
MONTH_FOLDER = re.compile(r"^\d{2}$")


def garden_setting(key, default, data_dir=None):
    """A setting from the garden.toml of the garden in use, or the default outside a garden: checking, backing up
    and upgrading work anywhere (rule 9). data_dir: the --data-dir given, if any."""
    from . import config

    try:
        _, settings = config.locate(data_dir)
    except Exception:
        return default
    return config.get(settings, key, default)


def configured_channel(data_dir=None):
    """Which versions count: upgrade.channel in garden.toml, else the default."""
    return garden_setting("upgrade.channel", DEFAULT_CHANNEL, data_dir)


def configured_backup_dir(chosen=None, data_dir=None):
    """Where backups go: the folder chosen (--backup-dir), else upgrade.backup_dir in garden.toml, else the default."""
    return chosen or garden_setting("upgrade.backup_dir", DEFAULT_BACKUP_DIR, data_dir)


def backup_dir(configured=None):
    """The backup folder: --backup-dir or upgrade.backup_dir, else ~/.backups/garden; ~ expanded on every platform."""
    return os.path.abspath(os.path.expanduser(configured or DEFAULT_BACKUP_DIR))


def garden_name(root):
    """A short name for the garden whose data folder is root, for backup names: its workspace folder's name."""
    workspace = os.path.dirname(os.path.abspath(root))
    name = os.path.basename(workspace) or "garden"
    return re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "garden"


def schema_of(database):
    """The schema version a database file holds (PRAGMA user_version), or None when there is no database."""
    if not database or not os.path.exists(database):
        return None
    connection = sqlite3.connect("file:%s?mode=ro" % database, uri=True)
    try:
        return connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()


def backup_names(root, version, schema, when, reason="before-upgrade", counter=1):
    """The two file names a backup gets, saying without opening them which garden, version and schema they hold.
    The stamp is the date and time it was made (YYYYmmdd-HHMMSS), so a name says when even when the file is copied
    elsewhere; counter: 2, 3, … for a second backup within the same second, so none overwrites another."""
    stamp = when.strftime("%Y%m%d-%H%M%S") + ("-%d" % counter if counter > 1 else "")
    stem = "garden.%s.v%s.schema%s.%s.%s" % (garden_name(root), re.sub(r"[^A-Za-z0-9_.+-]", "-", version),
                                             schema if schema is not None else 0, stamp, reason)
    return stem + ".sqlite", stem + ".text.tar.gz"


def backup(root, folder=None, reason="before-upgrade", now=None, described=None):
    """A copy of the database and an archive of the garden's text, in folder/<YYYY>/<MM>/ (upgrade.backup_dir,
    outside the garden, so they survive it). Returns {"database": path or None, "text": path, "schema": N,
    "version": V, "stale_text": [paths]}: stale_text lists text files behind the database (the database copy has
    those changes; `garden data dump` first puts them in the text too)."""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise GardenError("no data folder at %s" % root)

    now = now or datetime.datetime.now()
    version = current_version(described)
    database = db.db_path(root)
    schema = schema_of(database)
    month_folder = os.path.join(backup_dir(folder), now.strftime("%Y"), now.strftime("%m"))
    os.makedirs(month_folder, exist_ok=True)
    counter = 1
    database_name, text_name = backup_names(root, version, schema, now, reason)
    while any(os.path.exists(os.path.join(month_folder, name)) for name in (database_name, text_name)):
        counter += 1
        database_name, text_name = backup_names(root, version, schema, now, reason, counter)

    database_copy = None
    stale = []
    if os.path.exists(database):
        database_copy = os.path.join(month_folder, database_name)
        source = sqlite3.connect(database)
        target = sqlite3.connect(database_copy)
        try:
            source.backup(target)                                  # a consistent copy, even with garden open elsewhere
        finally:
            target.close()
            source.close()
        try:
            stale = dataops.stale_text(root)
        except (sqlite3.Error, GardenError):             # an empty or older database: the copy is made all the same
            stale = []

    archive = os.path.join(month_folder, text_name)
    with tarfile.open(archive, "w:gz") as text_archive:
        text_archive.add(root, arcname="data", filter=lambda member: _in_text_backup(member, root))
    return {"database": database_copy, "text": archive, "schema": schema, "version": version, "stale_text": stale}


def list_backups(folder=None, garden=None):
    """[{path, garden, version, schema, stamp, day, time, reason, kind, bytes}], newest first, from the file names
    alone. garden: only that garden's. Files whose names garden didn't make are left out (and never purged)."""
    base = backup_dir(folder)
    found = []
    for month_folder in month_folders(base):
        for name in os.listdir(month_folder):
            parts = BACKUP_NAME.match(name)
            if not parts or (garden and parts["garden"] != garden):
                continue
            path = os.path.join(month_folder, name)
            stamp = parts["stamp"]
            found.append(dict(parts.groupdict(), path=path, schema=int(parts["schema"]), bytes=os.path.getsize(path),
                              day="%s-%s-%s" % (stamp[:4], stamp[4:6], stamp[6:8]),
                              time="%s:%s:%s%s" % (stamp[9:11], stamp[11:13], stamp[13:15], stamp[15:])))
    return sorted(found, key=lambda entry: stamp_order(entry["stamp"]), reverse=True)


def month_folders(base):
    """<base>/<YYYY>/<MM> folders that exist, oldest first."""
    folders = []
    if not os.path.isdir(base):
        return folders
    for year in sorted(os.listdir(base)):
        year_folder = os.path.join(base, year)
        if not YEAR_FOLDER.match(year) or not os.path.isdir(year_folder):
            continue
        for month in sorted(os.listdir(year_folder)):
            if MONTH_FOLDER.match(month) and os.path.isdir(os.path.join(year_folder, month)):
                folders.append(os.path.join(year_folder, month))
    return folders


def stamp_order(stamp):
    """("YYYYmmdd-HHMMSS", counter): so a tenth backup in one second sorts after the ninth."""
    moment, _, counter = stamp[:15], None, stamp[16:]
    return moment, int(counter or 1)


def backup_sets(entries):
    """The backups grouped into sets (a database copy and its text archive), newest first."""
    sets = {}
    for entry in entries:
        key = (entry["stamp"], entry["garden"], entry["version"], entry["schema"], entry["reason"])
        sets.setdefault(key, []).append(entry)
    return [sets[key] for key in sorted(sets, key=lambda key: stamp_order(key[0]), reverse=True)]


def backups_to_purge(entries, keep):
    """The files of every set but the newest `keep` of each garden: what `garden upgrade backups --purge` removes."""
    kept = {}
    purge = []
    for backup_set in backup_sets(entries):
        garden = backup_set[0]["garden"]
        kept[garden] = kept.get(garden, 0) + 1
        if kept[garden] > keep:
            purge.extend(backup_set)
    return purge


def remove_backups(entries):
    """Delete these backup files, and any month or year folder left empty. Returns the bytes freed."""
    freed = 0
    for entry in entries:
        freed += entry["bytes"]
        os.remove(entry["path"])
        month_folder = os.path.dirname(entry["path"])
        for emptied in (month_folder, os.path.dirname(month_folder)):
            if os.path.isdir(emptied) and not os.listdir(emptied):
                os.rmdir(emptied)
    return freed


def disk_use(folder=None):
    """(sets, bytes) of every garden's backups in the backup folder, for garden doctor."""
    entries = list_backups(folder)
    return len(backup_sets(entries)), sum(entry["bytes"] for entry in entries)


def _in_text_backup(member, root):
    """tarfile filter: the garden's text, without what NOT_IN_TEXT_BACKUP names or the database files."""
    relative = member.name.split("/", 1)[1] if "/" in member.name else ""
    if any(relative == skipped or relative.startswith(skipped + "/") for skipped in NOT_IN_TEXT_BACKUP):
        return None
    if os.path.basename(relative).startswith(os.path.basename(db.db_path(root))):
        return None
    return member
