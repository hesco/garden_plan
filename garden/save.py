"""`garden save`: write the text dump and record it.

1. `garden data dump` (only files that changed are rewritten).
2. Shared data: the changed files under DATA (crops, seeds, templates, manifest.json) are committed in the git
   repository that holds DATA, as one commit with only those paths (anything else you have staged is left alone).
3. Your plan (DATA/local/plan: plantings, settings, local data): DATA/local is gitignored in this repository, so it is
   versioned on its own. If DATA/local is a git repository (create it with --init-local) the plan is committed there;
   otherwise it is archived to DATA/local/backup/plan-YYYYmmdd-HHMMSS.tar.gz.
--dry-run shows what would be written and committed."""
import datetime as dt
import os, subprocess, tarfile
import sys
from . import cli, db, identity, textio
from .db import GardenError
from .cli import OK, NOTHING

TARGET, NAME, HELP = "save", None, "dump the text, commit the shared data, version or archive your plan"
LOCAL_IGNORE = "# garden: version the plan, not generated files\ngarden.sqlite\n*.sqlite.new\nbackup/\nout/\nseed_ingest/\nhistory.git/\n.history-unavailable-warned\n.history-pending.json\n"


def add_arguments(p):
    p.add_argument("-m", "--message", metavar="MESSAGE", help="commit message (default: garden save, date, changed tables)")
    p.add_argument("--init-local", action="store_true", help="make DATA/local a git repository for your plan first")
    p.add_argument("--no-commit", action="store_true", help="dump and archive only; commit nothing")


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True)
    if check and r.returncode != 0:
        raise GardenError("git %s failed in %s: %s" % (" ".join(args), cwd, (r.stderr or r.stdout).strip()))
    return r


def ensure_identity(a, out, repository):
    """Give git the name and email it needs before committing in this repository, asking once if it has none (#167).

    Asks whether to set them globally (the default) or for this garden only. Without a terminal (--yes, a script)
    nobody agreed to change their global settings, so the suggestions go into this garden's repository only, and
    the user is told how to change them: a reminder, not a refusal."""
    gaps = identity.missing(repository)
    if not gaps:
        return

    out.info("git needs a name and email to credit changes to this garden's plan (%s)." % repository)
    someone_is_there = not a.yes and sys.stdin.isatty()
    name = email = None
    if "name" in gaps:
        name = cli.ask(a, "Name of gardener credited for changes to garden plan", identity.default_name())
    if "email" in gaps:
        email = cli.ask(a, "Email of gardener credited for changes to garden plan", identity.default_email())
    scope = "garden"
    if someone_is_there:
        scope = cli.ask(a, "Shall these settings be configured only for this one garden, or globally for all git "
                           "repos on this machine (garden/global)", "global", conv=identity_scope)
    identity.save(repository, name, email, scope)

    name, email = identity.configured(repository)
    where = "every git repository on this machine (~/.gitconfig)" if scope == "global" else "this garden only"
    out.info("Commits here are by %s <%s>, set for %s. To change that:" % (name, email, where))
    command = "git config --global" if scope == "global" else "git -C %s config" % repository
    out.info('  %s user.name "Your Name"' % command)
    out.info("  %s user.email you@example.org" % command)


def identity_scope(answer):
    """"global" or "garden" from what the user typed (g, global, this, garden, …); ValueError asks again."""
    answer = answer.strip().lower()
    if answer in ("global", "gl", "all", "everywhere"):
        return "global"
    if answer in ("garden", "this", "local", "only", "this one", "ga"):
        return "garden"
    raise ValueError(answer)


def repo_root(path):
    r = git(path, "rev-parse", "--show-toplevel", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def run(a, out):
    root = db.data_dir(a.data_dir)
    local = os.path.join(root, "local")
    if not a.dry_run:
        from . import model
        connection = db.connect(root)
        try:
            outcome = model.update(connection, root, skip_if_no_plan=True)
            for path in outcome["written"]:
                out.detail("wrote " + path)
            if outcome["skipped"]:
                out.info("Note: %s. The shared data is saved." % outcome["skipped"])
        finally:
            connection.close()
    con = db.connect(root, readonly=True)
    stale = textio.stale_files(con, root)
    texts = textio.render_all(con) if stale else {}
    con.close()
    shared = [p for p in stale if not p.startswith("local/")]
    plan = [p for p in stale if p.startswith("local/")]
    when = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    msg = a.message or "garden save %s: %s" % (when, ", ".join(sorted({os.path.splitext(os.path.basename(p))[0]
                                                                         for p in stale})) or "plan")
    if a.dry_run:
        out.info("Would write: %s" % (", ".join(stale) or "nothing (text matches the database)"))
    else:
        for rel in stale:
            textio.write_if_changed(os.path.join(root, rel), texts[rel])
            out.detail("wrote " + os.path.join(root, rel))
        if stale:
            out.info("Dumped %d file(s)." % len(stale))
    did = False

    # shared data in the enclosing repository
    top = repo_root(root)
    if a.no_commit:
        pass
    elif top is None:
        out.info("%s is not in a git repository: shared data not committed." % root)
    else:
        rel = os.path.relpath(root, top)
        st = git(top, "status", "--porcelain", "--", rel).stdout.splitlines()
        changed = [l[3:] for l in st if l[3:].strip()]
        if a.dry_run:      # files the dump would write count too
            changed = sorted(set(changed) | {os.path.join(rel, p) for p in shared})
        if not changed:
            out.info("Shared data: nothing to commit.")
        elif a.dry_run:
            out.info("Would commit in %s: %s" % (top, ", ".join(changed)))
        else:
            ensure_identity(a, out, top)
            git(top, "add", "-A", "--", rel)
            git(top, "commit", "-q", "-m", msg, "--", rel)
            out.info("Committed shared data in %s: %s" % (top, git(top, "log", "-1", "--format=%h %s").stdout.strip()))
            did = True

    # your plan
    if a.init_local and not os.path.isdir(os.path.join(local, ".git")):
        if a.dry_run:
            out.info("Would make %s a git repository." % local)
        else:
            os.makedirs(local, exist_ok=True)
            git(local, "init", "-q")
            with open(os.path.join(local, ".gitignore"), "w") as f:
                f.write(LOCAL_IGNORE)
            out.info("Made %s a git repository for your plan (push it to a private remote to back it up)." % local)
            ensure_identity(a, out, local)
    plan_dir = os.path.join(local, "plan")
    if not os.path.isdir(plan_dir):
        out.info("No plan to save yet (%s)." % plan_dir)
    elif os.path.isdir(os.path.join(local, ".git")) and not a.no_commit:
        st = git(local, "status", "--porcelain").stdout.strip() if not a.dry_run else ""
        if a.dry_run:
            out.info("Would commit your plan in %s." % local)
        elif not st:
            out.info("Plan: nothing to commit.")
        else:
            ensure_identity(a, out, local)
            git(local, "add", "-A")
            git(local, "commit", "-q", "-m", msg)
            out.info("Committed your plan in %s: %s" % (local, git(local, "log", "-1", "--format=%h %s").stdout.strip()))
            did = True
    else:
        name = os.path.join(local, "backup", "plan-%s.tar.gz" % dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
        if a.dry_run:
            out.info("Would archive your plan to %s." % name)
        else:
            os.makedirs(os.path.dirname(name), exist_ok=True)
            with tarfile.open(name, "w:gz") as t:
                t.add(plan_dir, arcname="plan")
                man = os.path.join(root, textio.MANIFEST)
                if os.path.exists(man):
                    t.add(man, arcname=textio.MANIFEST)
            out.info("Archived your plan to %s. (`garden save --init-local` versions it in git instead.)" % name)
            did = True
    if plan and not did and a.no_commit:
        out.info("Plan dumped; not committed (--no-commit).")
    return OK if (did or stale or a.dry_run) else NOTHING
