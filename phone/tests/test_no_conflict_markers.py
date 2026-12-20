"""No merge-conflict marker is left in the phone's code: one in the acceptance script stopped the emulator run
before its first check (2026-12-20), which only a full Android build would otherwise have shown."""
import os
import re

PHONE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER = re.compile(r"^(<{7}|>{7}|={7})( |$)", re.M)


def test_no_merge_conflict_marker_is_left_in_the_phones_code():
    marked = []
    for folder, subfolders, files in os.walk(PHONE):
        subfolders[:] = [name for name in subfolders if name not in ("build", "dist", ".git")]
        for name in files:
            if name.endswith((".py", ".toml", ".md", ".sh")):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8", errors="replace") as source:
                    if MARKER.search(source.read()):
                        marked.append(os.path.relpath(path, PHONE))
    assert marked == []
