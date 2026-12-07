#!/usr/bin/env python3
"""Deprecated: use `garden images fetch` (#29). This wrapper runs it for a release or two.

usage: python3 fetch_photos.py [garden_plan.ods] [PHOTODIR] [--only TEXT] [--sleep SECONDS]
The workbook argument is no longer needed: the varieties come from your garden's database. PHOTODIR is passed on as
--folder (default: DATA/local/photos, where the report looks)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def main(arguments):
    positional = [argument for argument in arguments if not argument.startswith("--")]
    options = []
    index = 0
    while index < len(arguments):
        if arguments[index] in ("--only", "--sleep") and index + 1 < len(arguments):
            options += arguments[index:index + 2]
            index += 2
            continue
        index += 1
    positional = [argument for argument in positional if argument not in options]
    folder = [argument for argument in positional if not argument.endswith(".ods")]
    print("scripts/fetch_photos.py is deprecated: running `garden images fetch` (the workbook is not needed).",
          file=sys.stderr)
    command = [sys.executable, "-m", "garden", "images", "fetch"] + options
    if folder:
        command += ["--folder", folder[0]]
    return subprocess.call(command)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
