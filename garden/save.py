"""`garden save`: write the text dump and record it.

1. `garden data dump` (only files that changed are rewritten).
2. Shared data: the changed files under DATA (crops, seeds, templates, manifest.json) are committed in the git
   repository that holds DATA, as one commit with only those paths (anything else you have staged is left alone).
3. Your plan (DATA/local/plan: plantings, settings, local data): DATA/local is gitignored in this repository, so it is
   versioned on its own. If DATA/local is a git repository (create it with --init-local) the plan is committed there;
   otherwise it is archived to DATA/local/backup/plan-YYYYmmdd-HHMMSS.tar.gz.
When the garden is a git repository of its own (`garden init` makes it one, #24), steps 2 and 3 are one commit of the
whole garden instead, pushed to [save] remote when [save] push is on (never forced). [save] git = false in garden.toml
turns that off.
--dry-run shows what would be written and committed."""
import dataclasses
import datetime as dt
import os, subprocess, tarfile
from . import db, textio
from .db import GardenError
from .cli import OK, NOTHING

TARGET, NAME, HELP = "save", None, "dump the text, commit the shared data, version or archive your plan"
LOCAL_IGNORE = "# garden: version the plan, not generated files\ngarden.sqlite\n*.sqlite.new\nbackup/\nout/\nseed_ingest/\n"


def add_arguments(p):
    p.add_argument("-m", "--message", metavar="MESSAGE", help="commit message (default: garden save, date, changed tables)")
    p.add_argument("--init-local", action="store_true", help="make DATA/local a git repository for your plan first")
    p.add_argument("--no-commit", action="store_true", help="dump and archive only; commit nothing")


@dataclasses.dataclass
class SaveResult:
    """What `save` did (or, on a dry run, would do). A GUI shows `messages`; the flags say what happened."""
    dumped: list = dataclasses.field(default_factory=list)       # text files written, relative to the data folder
    committed: list = dataclasses.field(default_factory=list)    # "abc1234 message" for each commit made
    pushed: str = None                                           # the push's message, when it pushed
    archived: str = None                                         # the plan archive's path
    messages: list = dataclasses.field(default_factory=list)     # what `garden save` prints, in order
    details: list = dataclasses.field(default_factory=list)      # what it prints with -v

    def say(self, message):
        self.messages.append(message)

    @property
    def did_something(self):
        return bool(self.dumped or self.committed or self.archived)


def save(data_folder, message=None, init_local=False, commit=True, dry_run=False, now=None):
    """Dump the text, then commit or archive it. Returns a SaveResult; raises GardenError when git fails."""
    result = SaveResult()
    now = now or dt.datetime.now()

    if not dry_run:
        refresh_calculated(data_folder, result)

    stale = dump_text(data_folder, result, dry_run)
    commit_message = message or default_message(stale, now)

    own_repository = workspace_repository(data_folder)
    if own_repository:
        workspace, settings = own_repository
        if init_local:
            result.say("%s is already a git repository of its own; --init-local is not needed." % workspace)
        save_workspace(result, workspace, settings, commit_message, commit, dry_run)
        return result

    shared = [path for path in stale if not path.startswith("local/")]
    commit_shared_data(result, data_folder, shared, commit_message, commit, dry_run)
    save_plan(result, data_folder, commit_message, init_local, commit, dry_run, now)

    plan_dumped = any(path.startswith("local/") for path in stale)
    if plan_dumped and not commit and not result.committed and not result.archived:
        result.say("Plan dumped; not committed (--no-commit).")
    return result


def refresh_calculated(data_folder, result):
    """Bring garden/model's cached tables up to date, so the dump carries current calculated values. A garden with
    no plan yet (#113) is saved without them, and the messages say so."""
    from . import model
    connection = db.connect(data_folder)
    try:
        outcome = model.update(connection, data_folder, skip_if_no_plan=True)
    finally:
        connection.close()
    for path in outcome["written"]:
        result.details.append("wrote " + path)
    if outcome["skipped"]:
        result.messages.append("Note: %s. The shared data is saved." % outcome["skipped"])


def dump_text(data_folder, result, dry_run):
    """Write the text files that no longer match the database. Returns their paths (relative)."""
    connection = db.connect(data_folder, readonly=True)
    stale = textio.stale_files(connection, data_folder)
    texts = textio.render_all(connection) if stale else {}
    connection.close()

    if dry_run:
        result.say("Would write: %s" % (", ".join(stale) or "nothing (text matches the database)"))
        return stale

    for relative_path in stale:
        textio.write_if_changed(os.path.join(data_folder, relative_path), texts[relative_path])
        result.details.append("wrote " + os.path.join(data_folder, relative_path))
    if stale:
        result.say("Dumped %d file(s)." % len(stale))
    result.dumped = list(stale)
    return stale


def default_message(stale, now):
    tables = sorted({os.path.splitext(os.path.basename(path))[0] for path in stale})
    return "garden save %s: %s" % (now.strftime("%Y-%m-%d %H:%M"), ", ".join(tables) or "plan")


def workspace_repository(data_folder):
    """The garden folder when it is a git repository of its own and [save] git is not off; else None."""
    from . import config, gitrepo, paths
    workspace = paths._ws_of(data_folder)
    if not workspace or not gitrepo.is_own_repository(workspace):
        return None
    settings = config.read(os.path.join(workspace, paths.CONFIG_NAME))
    if config.get(settings, "save.git", True) is False:
        return None
    if os.path.isdir(os.path.join(data_folder, "local", ".git")):
        return None                       # an older garden versions its plan in data/local (--init-local): keep that
    return workspace, settings


def save_workspace(result, workspace, settings, message, commit, dry_run):
    """One commit of the whole garden; then push when [save] push is on."""
    from . import config, gitrepo
    if not commit:
        result.say("Dumped; not committed (--no-commit).")
        return
    if dry_run:
        changed = gitrepo.changed_files(workspace)
        result.say("Would commit in %s: %s" % (workspace, ", ".join(changed[:12]) or "the dump above, if anything"))
        return

    committed = gitrepo.commit_all(workspace, message)
    if not committed:
        result.say("Nothing to commit in %s." % workspace)
        return
    result.committed.append(committed)
    result.say("Committed in %s: %s" % (workspace, committed))

    if config.get(settings, "save.push", False):
        remote = config.get(settings, "save.remote", "origin") or "origin"
        result.pushed = gitrepo.push(workspace, remote)["message"]
        result.say(result.pushed)


def commit_shared_data(result, data_folder, shared, message, commit, dry_run):
    """Commit the changed shared files (crops, seeds, templates, manifest) in the repository that holds the data
    folder, and only those paths: anything else you have staged is left alone."""
    if not commit:
        return
    top = repo_root(data_folder)
    if top is None:
        result.say("%s is not in a git repository: shared data not committed." % data_folder)
        return

    relative_folder = os.path.relpath(data_folder, top)
    status_lines = git(top, "status", "--porcelain", "--", relative_folder).stdout.splitlines()
    changed = [line[3:] for line in status_lines if line[3:].strip()]
    if dry_run:      # files the dump would write count too
        changed = sorted(set(changed) | {os.path.join(relative_folder, path) for path in shared})

    if not changed:
        result.say("Shared data: nothing to commit.")
    elif dry_run:
        result.say("Would commit in %s: %s" % (top, ", ".join(changed)))
    else:
        git(top, "add", "-A", "--", relative_folder)
        git(top, "commit", "-q", "-m", message, "--", relative_folder)
        last_commit = git(top, "log", "-1", "--format=%h %s").stdout.strip()
        result.committed.append(last_commit)
        result.say("Committed shared data in %s: %s" % (top, last_commit))


def save_plan(result, data_folder, message, init_local, commit, dry_run, now):
    """Your plan (DATA/local/plan): committed in DATA/local when that is a git repository, else archived."""
    local = os.path.join(data_folder, "local")
    if init_local and not os.path.isdir(os.path.join(local, ".git")):
        make_local_repository(result, local, dry_run)

    plan_folder = os.path.join(local, "plan")
    if not os.path.isdir(plan_folder):
        result.say("No plan to save yet (%s)." % plan_folder)
    elif os.path.isdir(os.path.join(local, ".git")) and commit:
        commit_plan(result, local, message, dry_run)
    else:
        archive_plan(result, data_folder, plan_folder, dry_run, now)


def make_local_repository(result, local, dry_run):
    if dry_run:
        result.say("Would make %s a git repository." % local)
        return
    os.makedirs(local, exist_ok=True)
    git(local, "init", "-q")
    with open(os.path.join(local, ".gitignore"), "w") as ignore_file:
        ignore_file.write(LOCAL_IGNORE)
    result.say("Made %s a git repository for your plan (push it to a private remote to back it up)." % local)


def commit_plan(result, local, message, dry_run):
    if dry_run:
        result.say("Would commit your plan in %s." % local)
        return
    if not git(local, "status", "--porcelain").stdout.strip():
        result.say("Plan: nothing to commit.")
        return
    git(local, "add", "-A")
    git(local, "commit", "-q", "-m", message)
    last_commit = git(local, "log", "-1", "--format=%h %s").stdout.strip()
    result.committed.append(last_commit)
    result.say("Committed your plan in %s: %s" % (local, last_commit))


def archive_plan(result, data_folder, plan_folder, dry_run, now):
    archive_path = os.path.join(data_folder, "local", "backup", "plan-%s.tar.gz" % now.strftime("%Y%m%d-%H%M%S"))
    if dry_run:
        result.say("Would archive your plan to %s." % archive_path)
        return
    os.makedirs(os.path.dirname(archive_path), exist_ok=True)
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(plan_folder, arcname="plan")
        manifest = os.path.join(data_folder, textio.MANIFEST)
        if os.path.exists(manifest):
            archive.add(manifest, arcname=textio.MANIFEST)
    result.archived = archive_path
    result.say("Archived your plan to %s. (`garden save --init-local` versions it in git instead.)" % archive_path)


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        raise GardenError("git %s failed in %s: %s" % (" ".join(args), cwd, (r.stderr or r.stdout).strip()))
    return r


def repo_root(path):
    r = git(path, "rev-parse", "--show-toplevel", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def run(a, out):
    result = save(db.data_dir(a.data_dir), message=a.message, init_local=a.init_local, commit=not a.no_commit,
                  dry_run=a.dry_run)
    for detail in result.details:
        out.detail(detail)
    for message in result.messages:
        out.info(message)
    return OK if (result.did_something or a.dry_run) else NOTHING
