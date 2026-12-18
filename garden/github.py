"""GitHub for `garden dev` (#178): the `gh` command when it's installed and signed in, else the REST API.

A gardener need not install `gh` (the maintainer, 2026-12-10: "If gh is not available, these targets ought to
gracefully degrade to using the REST API"). Without `gh`, a token comes from GITHUB_TOKEN (or GH_TOKEN). GitHub's own
permissions decide what a token may do, so these commands can do nothing the web pages wouldn't let you do.

Plain functions that return data and raise GardenError, so a GUI can use them too (#25).
"""
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

from .db import GardenError

REPOSITORY = "hesco/garden_plan"
API = "https://api.github.com"


def token():
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def gh_available():
    """True when `gh` is installed and signed in."""
    if not shutil.which("gh"):
        return False
    return subprocess.run(["gh", "auth", "status"], capture_output=True).returncode == 0


def request(method, path, fields=None):
    """Call the API: `gh api` when available, else HTTPS with a token. Returns the decoded JSON (or None)."""
    if gh_available():
        return gh_request(method, path, fields)
    if token():
        return rest_request(method, path, fields)
    raise GardenError("GitHub needs a sign-in: install `gh` and run `gh auth login`, or set GITHUB_TOKEN to a token "
                      "from https://github.com/settings/tokens")


def gh_request(method, path, fields):
    command = ["gh", "api", "-X", method, path]
    body = json.dumps(fields) if fields else None
    if body:
        command += ["--input", "-"]
    result = subprocess.run(command, input=body, capture_output=True, text=True)
    if result.returncode != 0:
        raise GardenError("gh api %s %s failed: %s" % (method, path, (result.stderr or result.stdout).strip()))
    return json.loads(result.stdout) if result.stdout.strip() else None


def rest_request(method, path, fields):
    data = json.dumps(fields).encode("utf-8") if fields else None
    call = urllib.request.Request(API + "/" + path.lstrip("/"), data=data, method=method)
    call.add_header("Authorization", "Bearer " + token())
    call.add_header("Accept", "application/vnd.github+json")
    call.add_header("User-Agent", "garden-dev")              # who is asking (rule 7): garden's own name, no disguise
    if data:
        call.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(call, timeout=30) as response:
            text = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        raise GardenError("GitHub said %d to %s %s: %s" % (error.code, method, path, error.read().decode("utf-8", "replace")[:300]))
    except urllib.error.URLError as error:
        raise GardenError("GitHub could not be reached (%s): offline?" % error.reason)
    return json.loads(text) if text.strip() else None


def pull_request_body(number):
    return (request("GET", "repos/%s/pulls/%d" % (REPOSITORY, number)) or {}).get("body") or ""


def pull_request_base(number):
    """The branch a pull request merges into: cli_client, desktop_client or master (@hesco, 2026-12-18)."""
    return ((request("GET", "repos/%s/pulls/%d" % (REPOSITORY, number)) or {}).get("base") or {}).get("ref") or "master"


def pull_request_files(number):
    """The paths a pull request changes, as GitHub lists them (#326)."""
    paths, page = [], 1
    while True:
        files = request("GET", "repos/%s/pulls/%d/files?per_page=100&page=%d" % (REPOSITORY, number, page)) or []
        paths += [changed["filename"] for changed in files]

        if len(files) < 100:
            return paths
        page += 1


def set_pull_request_body(number, body):
    request("PATCH", "repos/%s/pulls/%d" % (REPOSITORY, number), {"body": body})
