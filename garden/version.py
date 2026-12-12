"""The program version comes from git tags (`git describe --tags`); nothing is bumped by hand.

describe()  what `garden --version` shows: the raw `git describe --tags --dirty`, e.g. 0.12.0-3-gb701399-dirty.
pep440()    the same, in the form Python packaging needs (pyproject.toml reads garden.__version__):
            0.12.0 -> 0.12.0, 0.12.0-3-gb701399 -> 0.12.0.post3+gb701399, ...-dirty -> ...+gb701399.dirty;
            pre-releases 0.76.0-rc1 -> 0.76.0rc1, -beta.2 -> b2, -alpha -> a0, and a release candidate of one,
            0.76.0-alpha-rc01 -> 0.76.0a0.dev1 (a dev release sorts before its pre-release, as the candidate does).
Outside a git checkout (an installed copy) both fall back to the version recorded at install time.

The database/text schema version (schema.SCHEMA_VERSION, SQLite user_version) is a different thing: an integer
that `garden data migrate` counts through, so it stays a number in schema.py."""
import os, re, subprocess

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def describe():
    if os.path.exists(os.path.join(_ROOT, ".git")):
        try:
            # a fresh index first: right after a merge or checkout, stale file times would read as "-dirty"
            subprocess.run(["git", "-C", _ROOT, "update-index", "-q", "--refresh"], capture_output=True, timeout=10)
            r = subprocess.run(["git", "-C", _ROOT, "describe", "--tags", "--dirty", "--always"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        from importlib.metadata import version
        return version("garden")
    except Exception:
        return "unknown"


def pep440(desc=None):
    d = describe() if desc is None else desc
    dirty = d.endswith("-dirty")
    if dirty:
        d = d[:-len("-dirty")]
    pre = re.match(r"^v?(\d+(?:\.\d+)*)-(alpha|beta|rc)\.?(\d*)(?:-rc\.?(\d+))?(?:-(\d+)-g([0-9a-f]+))?$", d)
    if pre:                                              # a pre-release tag (#216)
        numbers, stage, number, candidate, commits, commit = pre.groups()
        v = numbers + {"alpha": "a", "beta": "b", "rc": "rc"}[stage] + str(int(number or 0))
        if candidate:
            v += ".dev%d" % int(candidate)
        elif commits:
            v += ".post%s" % commits
        local = ([commits] if candidate and commits else []) + (["g" + commit] if commit else []) \
            + (["dirty"] if dirty else [])
        return v + ("+" + ".".join(local) if local else "")
    m = re.match(r"^v?(\d+(?:\.\d+)*)(?:-(\d+)-g([0-9a-f]+))?$", d)
    if m:
        v = m.group(1) + (".post%s" % m.group(2) if m.group(2) else "")
        local = (["g" + m.group(3)] if m.group(3) else []) + (["dirty"] if dirty else [])
        return v + ("+" + ".".join(local) if local else "")
    if re.match(r"^[0-9a-f]{4,40}$", d):                 # no tag reachable: just a commit
        return "0+g%s%s" % (d, ".dirty" if dirty else "")
    if re.match(r"^\d+(\.\d+)*([.+][0-9A-Za-z.]+)?$", d):  # already a packaging version (installed copy)
        return d
    return "0+unknown"
