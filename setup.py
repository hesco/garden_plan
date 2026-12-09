"""Build hooks only; the package is described in pyproject.toml.

A package built from a git checkout records the version in garden/_version.py, so the installed copy, a source
tarball or a Flatpak build directory (none of them have .git) still knows it (#44)."""
import os

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.command.sdist import sdist

VERSION_FILE = os.path.join("garden", "_version.py")
VERSION_TEXT = '"""Written by the package build (setup.py) from `git describe --tags`; not tracked."""\nVERSION = %r\n'


def current_version():
    """git describe in a checkout; the recorded version in a tarball that already has one."""
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("garden_version", os.path.join(here, "garden", "version.py"))
    version_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(version_module)
    return version_module.describe()


def write_version(folder):
    path = os.path.join(folder, VERSION_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as version_file:
        version_file.write(VERSION_TEXT % current_version())


class BuildPyWithVersion(build_py):
    def run(self):
        super().run()
        write_version(self.build_lib)


class SdistWithVersion(sdist):
    def make_release_tree(self, base_dir, files):
        super().make_release_tree(base_dir, files)
        write_version(base_dir)


setup(cmdclass={"build_py": BuildPyWithVersion, "sdist": SdistWithVersion})
