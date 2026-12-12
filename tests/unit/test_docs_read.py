"""`garden docs` (#193): which page each part of the library opens, the library's list, one section as text, and the
check that every page is reached from docs/INDEX.md and every link goes somewhere. No viewer is started here."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import docs_read                             # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as page:
        page.write(text)


class LibraryTest(unittest.TestCase):
    def test_every_page_is_reached_from_the_index_and_every_link_goes_somewhere(self):
        unreached, broken = docs_read.unreachable_and_broken(ROOT)
        self.assertEqual(unreached, [], "pages nothing links from docs/INDEX.md")
        self.assertEqual(broken, [], "links to pages that don't exist")

    def test_the_list_follows_the_index(self):
        pages = docs_read.library(ROOT)
        self.assertEqual(pages[0], ("Using garden", "docs/app/", os.path.join("docs", "app", "README.md")))
        self.assertIn(("Growing science", "Growing through winter", os.path.join("docs", "ag_science", "winter.md")),
                      pages)
        self.assertEqual({section for section, _, _ in pages},
                         {"Using garden", "Growing science", "Developing garden", "Claude"})

    def test_each_part_opens_its_page(self):
        self.assertEqual(docs_read.page_for(None, ROOT), (os.path.join(ROOT, "docs", "INDEX.md"), None))
        for section, index in (("app", ("docs", "app")), ("ag_science", ("docs", "ag_science")), ("dev", ("docs", "dev")),
                               ("claude", (".claude",))):
            name = "index.md" if section == "claude" else "README.md"
            self.assertEqual(docs_read.page_for(section, ROOT), (os.path.join(ROOT, *index, name), None))
            self.assertTrue(os.path.exists(os.path.join(ROOT, *index, name)), "%s has its index" % section)

    def test_a_broken_link_and_an_orphan_page_are_reported(self):
        with tempfile.TemporaryDirectory() as root:
            write(os.path.join(root, "docs", "INDEX.md"), "# Index\n\n- [Here](here.md)\n- [Gone](gone.md)\n")
            write(os.path.join(root, "docs", "here.md"), "# Here\n")
            write(os.path.join(root, "docs", "orphan.md"), "# Nobody links me\n")
            unreached, broken = docs_read.unreachable_and_broken(root)
        self.assertEqual(unreached, [os.path.join("docs", "orphan.md")])
        self.assertEqual(broken, ["%s -> gone.md" % os.path.join("docs", "INDEX.md")])


class SectionTextTest(unittest.TestCase):
    def test_one_section_runs_to_the_next_heading_of_its_level(self):
        text = "# Top\n\n## One\na\n### Sub\nb\n## Two\nc\n"
        self.assertEqual(docs_read.section_text(text, "## One"), "## One\na\n### Sub\nb\n")
        self.assertEqual(docs_read.section_text(text, "## Two"), "## Two\nc\n")
        self.assertEqual(docs_read.section_text(text, None), text)


class ViewerStatusTest(unittest.TestCase):
    """#201: Textual is a dependency, but an install without it, or with one too old for MarkdownViewer, falls back."""

    def with_textual(self, textual, widgets):
        saved = {name: sys.modules.get(name) for name in ("textual", "textual.widgets")}
        self.addCleanup(lambda: [sys.modules.pop(name, None) if module is None else sys.modules.__setitem__(name, module)
                                 for name, module in saved.items()])
        sys.modules["textual"], sys.modules["textual.widgets"] = textual, widgets

    def test_a_current_textual_can_show_the_pages(self):
        import types
        self.with_textual(types.SimpleNamespace(__version__="2.1.2"), types.SimpleNamespace(MarkdownViewer=object))

        self.assertEqual(docs_read.viewer_status(), (True, "Textual 2.1.2"))

    def test_one_without_markdownviewer_is_too_old(self):
        import types
        self.with_textual(types.SimpleNamespace(__version__="0.1.13"), types.SimpleNamespace())

        usable, why = docs_read.viewer_status()

        self.assertFalse(usable)
        self.assertEqual(why, "Textual 0.1.13 is too old to have its Markdown viewer")

    def test_none_at_all(self):
        self.with_textual(None, None)                    # None in sys.modules makes the import fail

        self.assertEqual(docs_read.viewer_status(), (False, "Textual is not installed"))


class LinksTest(unittest.TestCase):
    """#204: a clicked link opens its page in the viewer only; a web address goes to the browser."""

    def test_which_links_belong_in_the_browser(self):
        self.assertTrue(docs_read.is_web_address("https://github.com/hesco/garden_plan/issues/81"))
        self.assertTrue(docs_read.is_web_address("mailto:someone@example.org"))
        self.assertFalse(docs_read.is_web_address("principles.md"))
        self.assertFalse(docs_read.is_web_address("../app/Usage.md#garden-docs"))

    def test_a_click_stays_in_the_viewer_and_a_web_address_goes_to_the_browser(self):
        try:
            from textual.widgets import Markdown, MarkdownViewer
        except ImportError:
            self.skipTest("Textual isn't installed here")
        import asyncio
        index = os.path.join(ROOT, "docs", "INDEX.md")
        app = docs_read.library_app(index)
        opened = []
        app.open_url = lambda url, **_: opened.append(url)

        async def click_twice():
            async with app.run_test() as pilot:
                viewer = app.query_one(MarkdownViewer)
                await pilot.pause()
                viewer.document.post_message(Markdown.LinkClicked(viewer.document, "app/README.md"))
                await pilot.pause()
                await pilot.pause()
                page = str(viewer.navigator.location)
                viewer.document.post_message(Markdown.LinkClicked(viewer.document, "https://example.org/"))
                await pilot.pause()
                return page

        page = asyncio.run(click_twice())

        self.assertTrue(page.endswith(os.path.join("app", "README.md")), page)
        self.assertEqual(opened, ["https://example.org/"], "only the web address opens in the browser")


if __name__ == "__main__":
    unittest.main()
