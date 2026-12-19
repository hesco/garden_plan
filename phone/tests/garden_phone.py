"""Briefcase runs this module, not the app, in test mode (`briefcase run android --test`): pytest over tests/,
then the exit line Briefcase watches for."""
import os
import sys
import tempfile
from pathlib import Path

import pytest


def run_tests():
    project_path = Path(__file__).parent.parent
    os.chdir(project_path)

    # garden keeps its settings under HOME; on the device, a throwaway folder
    os.environ["HOME"] = tempfile.mkdtemp()

    returncode = pytest.main(
        [
            "-vv",
            "--no-header",
            "--tb=native",
            "-p",
            "no:cacheprovider",
            "--color=no",
            str(project_path / "tests"),
        ]
    )
    print(f">>>>>>>>>> EXIT {returncode} <<<<<<<<<<")


if __name__ == "__main__" or os.environ.get("BRIEFCASE_MAIN_MODULE") == "tests.garden_phone":
    sys.exit(run_tests())
