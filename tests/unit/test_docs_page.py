"""garden docs PAGE: a page by name or path, forgiving about .md, case and - for _ (#288)."""

import os
import tempfile
import unittest

from garden import cli, docs_read


def write(root, relative_path, text="# a page\n"):
    path = os.path.join(root, relative_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as page:
        page.write(text)


class ResolvePageTest(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp()
        for page in ("README.md", "docs/INDEX.md", "docs/app/getting_started.md", "docs/dev/recovery.md",
                     "docs/app/notes.md", "docs/dev/notes.md"):
            write(self.root, page)

    def resolved(self, name):
        path, matches = docs_read.resolve_page(name, self.root)
        return (os.path.relpath(path, self.root) if path else None), matches

    def test_by_name(self):
        self.assertEqual(self.resolved("getting_started")[0], "docs/app/getting_started.md")

    def test_by_path_with_or_without_docs_and_md(self):
        for name in ("app/getting_started", "docs/app/getting_started", "docs/app/getting_started.md"):
            self.assertEqual(self.resolved(name)[0], "docs/app/getting_started.md", name)

    def test_forgiving_about_case_hyphens_and_spaces(self):
        for name in ("Getting-Started", "getting started", "GETTING_STARTED.md"):
            self.assertEqual(self.resolved(name)[0], "docs/app/getting_started.md", name)

    def test_more_than_one_match_lists_them_and_opens_none(self):
        self.assertEqual(self.resolved("notes"), (None, ["docs/app/notes.md", "docs/dev/notes.md"]))

    def test_the_path_settles_which(self):
        self.assertEqual(self.resolved("dev/notes")[0], "docs/dev/notes.md")

    def test_no_match_suggests_the_closest(self):
        self.assertEqual(self.resolved("recovry"), (None, ["docs/dev/recovery.md"]))


class PageWordTest(unittest.TestCase):

    def test_a_page_name_becomes_read_page(self):
        self.assertEqual(cli.page_word_to_subcommand(["docs", "dev/recovery.md"]), ["docs", "read", "dev/recovery.md"])

    def test_options_before_the_target_are_kept(self):
        self.assertEqual(cli.page_word_to_subcommand(["--no-color", "docs", "recovery"]),
                         ["--no-color", "docs", "read", "recovery"])

    def test_sections_and_subcommands_are_unchanged(self):
        for words in (["docs"], ["docs", "app"], ["docs", "dev"], ["docs", "--list"], ["docs", "read", "x"],
                      ["docs", "rebuild"]):
            self.assertEqual(cli.page_word_to_subcommand(words), words)

    def test_other_targets_are_unchanged(self):
        self.assertEqual(cli.page_word_to_subcommand(["plant", "kale"]), ["plant", "kale"])


if __name__ == "__main__":
    unittest.main()
