"""The plan's history (#295): a snapshot of the garden's text dump after every change, kept by garden itself.

A gardener who doesn't know git still gets undo, "my plan as it was on Tuesday" and a safe way to try things out.
The history is a standard git repository, written by dulwich (pure Python), so neither git nor git skills are
needed, and git itself can read it.

Where it is kept:
- Every garden: its own store, DATA/local/history.git, a bare repository holding the whole text dump. This is the
  history `garden history` lists and restores from.
- A garden whose plan folder (DATA/local) is a git repository (`garden save --init-local`, #24) also gets each
  change committed there, the plan's text files only, as `garden save` does; not when the gardener has other
  changes of their own staged there.

When (Q1 on #295, set by history.snapshot in garden.toml, asked by `garden init`):
- on-close (the default): when garden closes after a change (on the command line, each command that changed the
  plan; the window, when it shuts down cleanly), and whenever the gardener asks (`garden history save`, the
  window's commit button).
- periodic: changes wait, and are kept together after history.changes of them or history.minutes after the first,
  as well as on close and when asked.

Commits are made with garden's own settings, never the user's global git config: a `commit.gpgsign` there would
otherwise make every change try to sign (measured on #295). Without dulwich, garden warns once per garden and
carries on (rule 9).
"""
import csv
import io
import json
import os
import tempfile
import time

from . import codes, db, dataops, schema, textio
from .db import GardenError

STORE = os.path.join("local", "history.git")
WARNED_MARKER = os.path.join("local", ".history-unavailable-warned")
PENDING = os.path.join("local", ".history-pending.json")
GARDEN_IDENTITY = b"garden <garden@localhost>"
MESSAGE_CHANGE_LINES = 20
REFERENCE = b"refs/heads/master"


def available():
    """True when dulwich can be imported."""
    try:
        import dulwich.repo
    except ImportError:
        return False
    return True


def warn_once(root, out):
    """Say once per garden that its history isn't kept, and how to get it; never stop the command (rule 9)."""
    marker = os.path.join(root, WARNED_MARKER)
    if os.path.exists(marker):
        return

    out.info("Note: the history of this plan isn't being kept: garden needs the dulwich library for that "
             "(Debian: apt install python3-dulwich). Your change is saved; this note is shown once.")

    try:
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        open(marker, "w").close()
    except OSError:
        pass


# ------------------------------------------------------------------------------------------- when to take a snapshot
def database_fingerprint(root):
    """(size, mtime) of the database and its write-ahead log, or None when there is no database yet.

    Compared before and after a command, it says whether the command wrote anything, without rendering the dump
    after every `garden plant list`."""
    path = db.db_path(root)
    if not os.path.exists(path):
        return None

    fingerprint = []
    for candidate in (path, path + "-wal"):
        if os.path.exists(candidate):
            status = os.stat(candidate)
            fingerprint.append((status.st_size, status.st_mtime_ns))
    return tuple(fingerprint)


def plan_repository(root):
    """DATA/local when the gardener has made it a git repository (#24), else None."""
    local = os.path.join(root, "local")
    if os.path.isdir(os.path.join(local, ".git")):
        return local
    return None


# ------------------------------------------------------------------------------------------- what changed, in words
def rows_by_key(table_name, text):
    """{key tuple: {column: value}} for a table's CSV text; rows of a table with no key are keyed by position."""
    reader = csv.reader(io.StringIO(text))
    header = next(reader, None) or []
    key_columns = schema.TABLES[table_name][2] or []
    rows = {}

    for position, values in enumerate(reader):
        row = dict(zip(header, values))
        if key_columns:
            key = tuple(row.get(column, "") for column in key_columns)
        else:
            key = (str(position),)
        rows[key] = row
    return rows


def row_label(table_name, row, key):
    """A row named as a gardener would name it: the planting's variety and succession, else its key."""
    if table_name == "plantings":
        return "%s #%s" % (row.get("species_variety", ""), row.get("planting_number", ""))

    code_spaces = {table: space for space, table in codes.SPACES.items()}
    if table_name in code_spaces and row.get("number", "").isdigit():
        code = codes.code_text(code_spaces[table_name], row["number"])
        description = "code %s (%s %s)" % (code, row.get("kind", ""), row.get("name", ""))
        return description.replace(" )", ")")
    return " | ".join(part for part in key if part)


def describe_table_change(table_name, old_text, new_text):
    """Lines like "Kale 'Dwarf Siberian' — seed #1: bags_to_plant 4 → 0" for one table's text before and after."""
    old_rows = rows_by_key(table_name, old_text or "")
    new_rows = rows_by_key(table_name, new_text or "")
    lines = []

    for key, row in new_rows.items():
        if key not in old_rows:
            lines.append("%s: added" % row_label(table_name, row, key))
            continue

        old_row = old_rows[key]
        changed = ["%s %s → %s" % (column, old_row.get(column, "") or "(blank)", value or "(blank)")
                   for column, value in row.items() if old_row.get(column, "") != value]
        if changed:
            lines.append("%s: %s" % (row_label(table_name, row, key), ", ".join(changed)))

    for key, row in old_rows.items():
        if key not in new_rows:
            lines.append("%s: removed" % row_label(table_name, row, key))
    return lines


def table_for_path():
    """{text path: table name}."""
    return {details[0]: name for name, details in schema.TABLES.items()}


def describe_changes(old_texts, new_texts):
    """The plain-words lines for every table whose text differs."""
    tables = table_for_path()
    lines = []

    for path in sorted(set(old_texts) | set(new_texts)):
        if old_texts.get(path) == new_texts.get(path) or path not in tables:
            continue
        lines.extend(describe_table_change(tables[path], old_texts.get(path), new_texts.get(path)))
    return lines


def commit_message(change_lines, command_line, subject=None):
    """First line: the change, or how many there were; then the command and every change (up to a limit)."""
    plan_lines = [line for line in change_lines if not line.startswith("code ")] or change_lines
    if subject:
        pass
    elif len(plan_lines) == 1:
        subject = plan_lines[0]
    elif plan_lines:
        subject = "%d changes to the plan" % len(plan_lines)
    else:
        subject = "Plan saved"

    body = []
    if command_line:
        body.append(command_line)
    if len(change_lines) > 1 or (subject and change_lines):
        body.extend(change_lines[:MESSAGE_CHANGE_LINES])
        if len(change_lines) > MESSAGE_CHANGE_LINES:
            body.append("… and %d more" % (len(change_lines) - MESSAGE_CHANGE_LINES))

    return subject + ("\n\n" + "\n".join(body) if body else "") + "\n"


# ------------------------------------------------------------------------------------------- the garden's own store
def open_store(root):
    """The garden's own bare repository, made the first time."""
    from dulwich.repo import Repo

    path = os.path.join(root, STORE)
    if os.path.isdir(path):
        return Repo(path)
    os.makedirs(path)
    return Repo.init_bare(path)


def tree_texts(repository, tree_id):
    """{path: text} of the text dump's files in a commit's tree (a plan repository may hold other files too)."""
    from dulwich.object_store import iter_tree_contents

    dump_paths = set(table_for_path()) | {textio.MANIFEST}
    texts = {}
    for entry in iter_tree_contents(repository.object_store, tree_id):
        path = entry.path.decode("utf-8")
        if path in dump_paths:
            texts[path] = repository.object_store[entry.sha].data.decode("utf-8")
    return texts


def head_commit(repository):
    try:
        return repository[repository.refs[REFERENCE]]
    except KeyError:
        return None


def commit_to_store(repository, texts, message):
    """A commit of exactly these texts on top of the last one; returns its id."""
    from dulwich.index import commit_tree
    from dulwich.objects import Blob, Commit

    entries = []
    for path, text in sorted(texts.items()):
        blob = Blob.from_string(text.encode("utf-8"))
        repository.object_store.add_object(blob)
        entries.append((path.encode("utf-8"), blob.id, 0o100644))

    commit = Commit()
    commit.tree = commit_tree(repository.object_store, entries)
    parent = head_commit(repository)
    commit.parents = [parent.id] if parent else []
    commit.author = commit.committer = GARDEN_IDENTITY
    commit.author_time = commit.commit_time = int(time.time())
    commit.author_timezone = commit.commit_timezone = time.localtime().tm_gmtoff
    commit.encoding = b"UTF-8"
    commit.message = message.encode("utf-8")

    repository.object_store.add_object(commit)
    repository.refs[REFERENCE] = commit.id
    return commit.id


# ------------------------------------------------------------------------------------------- the plan's own repository
def plan_texts(texts):
    """{path under DATA/local: text} for the files that live in the plan's repository."""
    prefix = "local" + os.sep
    return {path[len(prefix):]: text for path, text in texts.items() if path.startswith(prefix)}


def commit_to_plan_repository(local, texts, message):
    """Write the plan's files and commit just them in the gardener's own repository (#24).

    Returns the commit id, or None when the gardener has other changes staged there: garden doesn't commit
    their work under its own message, and the caller keeps the snapshot in its own store instead."""
    from dulwich import porcelain
    from dulwich.repo import Repo

    repository = Repo(local)
    ours = set(texts)
    staged = porcelain.status(repository).staged
    staged_paths = {path.decode("utf-8") if isinstance(path, bytes) else path
                    for kind in staged.values() for path in kind}
    if staged_paths - ours:
        return None

    for path, text in texts.items():
        textio.write_if_changed(os.path.join(local, path), text)
    porcelain.add(repository, [os.path.join(local, path) for path in sorted(texts)])

    staged = porcelain.status(repository).staged
    if not any(staged.values()):
        return None
    return porcelain.commit(repository, message=message.encode("utf-8"), author=GARDEN_IDENTITY,
                            committer=GARDEN_IDENTITY, sign=False, no_verify=True)


# ------------------------------------------------------------------------------------------- taking a snapshot
def current_texts(root):
    connection = db.connect(root, readonly=True)
    try:
        return textio.render_all(connection)
    finally:
        connection.close()


def only_new_codes(old_texts, new_texts):
    """True when the only difference is codes handed out (`garden plant list` gives each planting one, #229).

    Those aren't changes to the plan a gardener would undo, so they ride along with the next real snapshot."""
    code_paths = {schema.TABLES[table][0] for table in codes.SPACES.values()}
    changed = {path for path in set(old_texts) | set(new_texts) if old_texts.get(path) != new_texts.get(path)}
    return bool(changed & code_paths) and changed <= code_paths | {textio.MANIFEST}


def snapshot(root, command_line="", subject=None, keep_unchanged=False):
    """Record the plan as it is now, if it differs from the last snapshot.

    The garden's own store always gets the snapshot: it is the history `garden history` reads, and it is there even
    when the gardener's own repository has work of theirs staged. A plan that is its own git repository (#24) also
    gets the plan's files committed there, as `garden save` would, unless the gardener has other changes staged.
    keep_unchanged: a snapshot the gardener asked for with a note marks that moment even when the plan is as the
    last one left it (#356; @hesco, in chat, 2026-12-24 06:50).
    Returns {"id", "message", "where", "plan_commit"} or None when nothing changed."""
    texts = current_texts(root)
    repository = open_store(root)
    parent = head_commit(repository)
    old_texts = tree_texts(repository, parent.tree) if parent else {}
    if old_texts == texts and not keep_unchanged:
        return None
    if parent and subject is None and only_new_codes(old_texts, texts):
        return None

    change_lines = describe_changes(old_texts, texts) if parent else []
    message = commit_message(change_lines, command_line, subject)
    commit_id = commit_to_store(repository, texts, message)

    plan_commit = None
    local = plan_repository(root)
    if local and plan_texts(texts) != plan_texts(old_texts):
        plan_commit = commit_to_plan_repository(local, plan_texts(texts), message)

    return {"id": commit_id.decode("ascii"), "message": message, "where": os.path.join(root, STORE),
            "plan_commit": plan_commit.decode("ascii") if plan_commit else None}


def ensure_baseline(root):
    """The first snapshot, taken before the first change garden records, so that change can be undone too."""
    if database_fingerprint(root) is None or not available():
        return None
    if entries(root, limit=1):
        return None
    return snapshot(root, subject="The plan when garden began keeping its history")


def after_command(root, before, command_line, out):
    """Called by the command line after a command succeeds. When the command changed the database, the change is
    counted, and the snapshot is taken if the garden's schedule says it is due (Q1 on #295):
    - on-close (the default): each command is the application closing, so now;
    - periodic: once history.changes changes have built up, or history.minutes have passed since the first of them.
    Returns the snapshot, or None."""
    if database_fingerprint(root) in (before, None):
        return None
    if not available():
        warn_once(root, out)
        return None

    if not differs_from_last_snapshot(root):
        return None

    pending = record_change(root, command_line)
    if setting(root, "history.snapshot") == "on-close" or is_due(root, pending):
        return save_now(root)
    return None


def differs_from_last_snapshot(root):
    """True when the plan differs from the last snapshot by more than codes handed out by a listing."""
    repository = open_store(root)
    parent = head_commit(repository)
    if parent is None:
        return True

    old_texts = tree_texts(repository, parent.tree)
    texts = current_texts(root)
    return old_texts != texts and not only_new_codes(old_texts, texts)


def save_now(root, subject=None, keep_unchanged=None):
    """A snapshot now, of every change waiting for one: the commit button, `garden history save`, and the window
    closing cleanly all come here. With a note the gardener wrote (subject), one is always kept, so the note marks
    this moment in the history; without one, or with keep_unchanged=False (Ctrl-S's own words, #482), None when
    nothing changed since the last snapshot."""
    if keep_unchanged is None:
        keep_unchanged = bool(subject)
    pending = read_pending(root)
    result = snapshot(root, "\n".join(pending["commands"]), subject, keep_unchanged=keep_unchanged)
    clear_pending(root)
    return result


def close(root):
    """For the window (garden serve) when it shuts down cleanly: keep whatever hasn't been kept yet."""
    if not available() or database_fingerprint(root) is None:
        return None
    return save_now(root)


def save_if_due(root):
    """Called before each command: in periodic mode, changes waiting longer than history.minutes are kept now, so
    a gardener who comes back after lunch finds them in the history."""
    if not available() or setting(root, "history.snapshot") != "periodic":
        return None
    pending = read_pending(root)
    if pending["changes"] and is_due(root, pending):
        return save_now(root)
    return None


# ------------------------------------------------------------------------------------------- changes waiting
def setting(root, key):
    """A history.* setting from the garden's garden.toml, or its default."""
    from . import config, paths

    workspace = paths._ws_of(root)
    settings = {}
    if workspace:
        try:
            settings = config.read(os.path.join(workspace, paths.CONFIG_NAME))
        except (OSError, ValueError):
            settings = {}

    convert, default, _ = config.KEYS[key]
    value = config.get(settings, key)
    if value is None:
        return default
    try:
        return convert(value)
    except (ValueError, TypeError):
        return default


def pending_path(root):
    return os.path.join(root, PENDING)


def read_pending(root):
    """{"changes": how many, "first": epoch seconds of the first, "commands": [the command lines]}."""
    try:
        with open(pending_path(root), encoding="utf-8") as pending_file:
            pending = json.load(pending_file)
    except (OSError, ValueError):
        pending = {}
    return {"changes": pending.get("changes", 0), "first": pending.get("first"),
            "commands": pending.get("commands", [])}


def record_change(root, command_line):
    pending = read_pending(root)
    pending["changes"] += 1
    pending["first"] = pending["first"] or time.time()
    if command_line:
        pending["commands"].append(command_line)

    os.makedirs(os.path.dirname(pending_path(root)), exist_ok=True)
    with open(pending_path(root), "w", encoding="utf-8") as pending_file:
        json.dump(pending, pending_file)
    return pending


def clear_pending(root):
    try:
        os.remove(pending_path(root))
    except FileNotFoundError:
        pass


def is_due(root, pending):
    if pending["changes"] >= setting(root, "history.changes"):
        return True
    waited = time.time() - (pending["first"] or time.time())
    return waited >= setting(root, "history.minutes") * 60


# ------------------------------------------------------------------------------------------- reading and restoring
def history_repository(root):
    """garden's own store, or None before the first snapshot."""
    from dulwich.repo import Repo

    path = os.path.join(root, STORE)
    if not os.path.isdir(path):
        return None
    return Repo(path)


def entries(root, limit=None):
    """The snapshots, newest first: [{"id", "short", "when" (epoch seconds), "subject", "message"}]."""
    if not available():
        raise GardenError("The plan's history needs the dulwich library (Debian: apt install python3-dulwich).")

    repository = history_repository(root)
    if repository is None:
        return []
    try:
        head = repository.refs[REFERENCE]
    except KeyError:
        return []

    found = []
    for walk_entry in repository.get_walker(include=[head], max_entries=limit):
        commit = walk_entry.commit
        message = commit.message.decode("utf-8", "replace")
        found.append({"id": commit.id.decode("ascii"), "short": commit.id.decode("ascii")[:8],
                      "when": commit.commit_time, "subject": message.splitlines()[0] if message else "",
                      "message": message})
    return found


def find_entry(root, wanted):
    """The snapshot named by an id (or its first letters) or a date: the last snapshot made on or before it.

    A date is YYYY-MM-DD or "YYYY-MM-DD HH:MM", in local time."""
    snapshots = entries(root)
    by_id = [entry for entry in snapshots if entry["id"].startswith(wanted.lower())]
    if len(by_id) == 1:
        return by_id[0]
    if len(by_id) > 1:
        raise GardenError("%r names %d snapshots; give more of the id." % (wanted, len(by_id)))

    moment = parse_moment(wanted)
    if moment is None:
        raise GardenError("No snapshot %r. `garden history` lists them, with ids and dates." % wanted)
    for entry in snapshots:
        if entry["when"] <= moment:
            return entry
    raise GardenError("The history starts after %s; the first snapshot is from %s."
                      % (wanted, time.strftime("%Y-%m-%d %H:%M", time.localtime(snapshots[-1]["when"]))
                         if snapshots else "(none yet)"))


def parse_moment(text):
    """Epoch seconds at the end of the given day or minute (local time), or None if it isn't a date."""
    for pattern, end_of in (("%Y-%m-%d %H:%M", 59), ("%Y-%m-%d", 24 * 3600 - 1)):
        try:
            return time.mktime(time.strptime(text.strip(), pattern)) + end_of
        except ValueError:
            continue
    return None


def restore(root, wanted, command_line=""):
    """Bring the plan back to a snapshot. Nothing is lost (rule 4): the plan as it is now is snapshotted first,
    the database is backed up by the load, and the restored plan is itself a new snapshot.

    Returns {"restored": entry, "before": snapshot or None, "after": snapshot or None}."""
    entry = find_entry(root, wanted)
    pending = read_pending(root)
    before = snapshot(root, "\n".join(pending["commands"] + ["before restoring " + entry["short"]]))
    clear_pending(root)

    repository = history_repository(root)
    restored_texts = tree_texts(repository, repository[entry["id"].encode("ascii")].tree)
    texts = current_texts(root)
    texts.update(restored_texts)

    with tempfile.TemporaryDirectory(prefix="garden-restore-") as staging:
        for path, text in texts.items():
            textio.write_if_changed(os.path.join(staging, path), text)
        data, _warnings = dataops.read_text(staging)
    dataops.load_text(root, data)

    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["when"]))
    after = snapshot(root, command_line or "garden history restore " + wanted,
                     subject="Restored the plan as it was on %s (%s)" % (when, entry["short"]))
    return {"restored": entry, "before": before, "after": after}
