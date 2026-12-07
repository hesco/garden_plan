"""Your garden as a git repository of its own (#24): every `garden save` a commit, optionally pushed.

No prompts and no printing (CLAUDE.md, #25): `garden init`, `garden save` and `garden doctor` call these and say what
happened. git is optional: callers check available() and fall back to an archive without it.
"""
import os
import shutil
import subprocess

from .db import GardenError

WORKSPACE_IGNORE = """# garden: version your garden, not what it makes or fetches (garden init, #24)
{data}/local/garden.sqlite
{data}/local/*.sqlite.new
{data}/local/backup/
{data}/local/out/
{data}/local/calculated/
{data}/local/seed_ingest/**/*.html
{data}/local/seed_ingest/**/images/
{data}/local/photos/
photos/
.~lock.*
"""
IDENTITY_HINT = ("git has no name and email for commits yet: git config --global user.name \"Your Name\"; "
                 "git config --global user.email you@example.org; then `garden save`")


def available():
    return shutil.which("git") is not None


def git(folder, *arguments, check=True):
    """Run git in folder. GardenError with git's message when check and it fails."""
    result = subprocess.run(["git", "-C", folder] + list(arguments), capture_output=True, text=True)
    if check and result.returncode != 0:
        raise GardenError("git %s failed in %s: %s" % (" ".join(arguments), folder,
                                                       (result.stderr or result.stdout).strip()))
    return result


def repo_root(path):
    """The top folder of the git repository holding path, or None."""
    if not available() or not os.path.isdir(path):
        return None
    result = git(path, "rev-parse", "--show-toplevel", check=False)
    return os.path.realpath(result.stdout.strip()) if result.returncode == 0 else None


def is_own_repository(workspace):
    """True when the workspace is the top of a git repository (not a folder inside another one)."""
    return repo_root(workspace) == os.path.realpath(workspace)


def has_identity(folder):
    for setting in ("user.name", "user.email"):
        if not git(folder, "config", setting, check=False).stdout.strip():
            if not os.environ.get("GIT_AUTHOR_NAME" if setting == "user.name" else "GIT_AUTHOR_EMAIL"):
                return False
    return True


def ignore_text(workspace, data_folder):
    """The workspace's .gitignore, with the data folder's path in it (it is "data" unless garden.toml says not)."""
    relative = os.path.relpath(os.path.abspath(data_folder), os.path.abspath(workspace))
    if relative.startswith(os.pardir):
        relative = "data"                          # the data folder lives elsewhere: nothing of it is in here
    return WORKSPACE_IGNORE.format(data=relative.replace(os.sep, "/"))


def init_workspace(workspace, data_folder, message="garden init"):
    """Make the workspace a git repository with a .gitignore, and commit what is there.

    Returns {"initialised": bool, "committed": "abc1234 garden init" or None, "note": text or None}. Leaves an
    existing repository alone (initialised False). A missing git identity leaves the repository uncommitted, with a
    note saying how to set one."""
    if not available():
        raise GardenError("git is not installed")
    if repo_root(workspace):
        return {"initialised": False, "committed": None,
                "note": "%s is already inside a git repository (%s)" % (workspace, repo_root(workspace))}

    git(workspace, "init", "-q")
    ignore_path = os.path.join(workspace, ".gitignore")
    if not os.path.exists(ignore_path):
        with open(ignore_path, "w", encoding="utf-8") as ignore_file:
            ignore_file.write(ignore_text(workspace, data_folder))

    if not has_identity(workspace):
        return {"initialised": True, "committed": None, "note": IDENTITY_HINT}
    return {"initialised": True, "committed": commit_all(workspace, message), "note": None}


def changed_files(workspace):
    """Paths git would commit (new, changed or deleted), relative to the workspace."""
    lines = git(workspace, "status", "--porcelain", "--untracked-files=all").stdout.splitlines()
    return [line[3:] for line in lines if line[3:].strip()]


def commit_all(workspace, message):
    """Commit everything in the workspace that is not ignored. Returns "abc1234 message", or None when there was
    nothing to commit."""
    if not changed_files(workspace):
        return None
    if not has_identity(workspace):
        raise GardenError(IDENTITY_HINT)
    git(workspace, "add", "-A")
    git(workspace, "commit", "-q", "-m", message)
    return git(workspace, "log", "-1", "--format=%h %s").stdout.strip()


def push(workspace, remote):
    """Push the current branch to remote, never forcing. Returns {"pushed": bool, "message": text}."""
    if remote not in git(workspace, "remote").stdout.split():
        return {"pushed": False, "message": "no remote named %r: git -C %s remote add %s URL" % (remote, workspace, remote)}
    branch = git(workspace, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    result = git(workspace, "push", "--porcelain", remote, "HEAD:refs/heads/%s" % branch, check=False)
    if result.returncode == 0:
        return {"pushed": True, "message": "pushed %s to %s" % (branch, remote)}
    reason = (result.stderr or result.stdout).strip().splitlines()
    hint = ""
    if any("rejected" in line or "non-fast-forward" in line or "fetch first" in line for line in reason):
        hint = "; the remote has commits you do not: git -C %s pull --rebase %s %s, then garden save" % (
            workspace, remote, branch)
    return {"pushed": False, "message": "push to %s failed: %s%s" % (remote, reason[-1] if reason else "", hint)}


def status(workspace):
    """What doctor reports: {"repository": bool, "changes": n, "branch", "remotes": [...], "ahead": n or None,
    "behind": n or None}. Ahead/behind are as of the last fetch (doctor does not touch the network)."""
    if not is_own_repository(workspace):
        return {"repository": False}
    branch = git(workspace, "rev-parse", "--abbrev-ref", "HEAD", check=False).stdout.strip()
    counts = git(workspace, "rev-list", "--left-right", "--count", "HEAD...@{upstream}", check=False)
    ahead = behind = None
    if counts.returncode == 0 and counts.stdout.split():
        ahead, behind = (int(number) for number in counts.stdout.split())
    return {"repository": True, "changes": len(changed_files(workspace)), "branch": branch,
            "remotes": git(workspace, "remote").stdout.split(), "ahead": ahead, "behind": behind}
