"""The program version comes from git tags (`git describe --tags`); nothing is bumped by hand.

describe()  what `garden --version` shows: the raw `git describe --tags --dirty`, e.g. 0.12.0-3-gb701399-dirty.
pep440()    the same, in the form Python packaging needs (pyproject.toml reads garden.__version__):
            0.12.0 -> 0.12.0, 0.12.0-3-gb701399 -> 0.12.0.post3+gb701399, ...-dirty -> ...+gb701399.dirty.
Outside a git checkout (an installed copy, a source tarball) they use garden/_version.py, which the build writes
(setup.py), then the version recorded at install time.

The database/text schema version (schema.SCHEMA_VERSION, SQLite user_version) is a different thing: an integer
that `garden data migrate` counts through, so it stays a number in schema.py."""
import os, re, subprocess

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def describe():
    if os.path.exists(os.path.join(_ROOT, ".git")):
        try:
            r = subprocess.run(["git", "-C", _ROOT, "describe", "--tags", "--dirty", "--always"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    recorded = recorded_version()
    if recorded:
        return recorded
    try:
        from importlib.metadata import version
        return version("garden")
    except Exception:
        return "unknown"


def recorded_version():
    """The version the package build wrote into garden/_version.py, or None (read as text: setup.py loads this
    module on its own, outside the package)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_version.py")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as version_file:
        found = re.search(r"^VERSION = ['\"](.+)['\"]$", version_file.read(), re.M)
    return found.group(1) if found else None


def pep440(desc=None):
    d = describe() if desc is None else desc
    dirty = d.endswith("-dirty")
    if dirty:
        d = d[:-len("-dirty")]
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
