"""`garden dev recipe` (#176, ported from scripts/pr-test-recipe): the template's how-to-test section, filled in and
put into a pull request's description. Only the text is checked here; GitHub is never reached."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # tests/unit/ -> the repository
sys.path.insert(0, ROOT)
from garden import dev_recipe                            # noqa: E402

FOOTER = "\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)"


class RecipeSectionTest(unittest.TestCase):
    def test_the_number_steps_and_checks_are_filled_in(self):
        section = dev_recipe.recipe_section(42, "garden plant list\n#   ok", reproduce="garden x\n#   broken",
                                            code_root=ROOT)
        self.assertTrue(section.startswith(dev_recipe.START) and section.endswith(dev_recipe.END))
        self.assertIn("garden dev try 42", section)
        self.assertNotIn("NN", section)
        self.assertIn("**0. How to reproduce the issue**", section)
        self.assertIn("garden x\n#   broken", section)
        self.assertIn("**2. Check**\n\ngarden plant list\n#   ok", section)

    def test_without_steps_to_reproduce_step_zero_is_left_out(self):
        section = dev_recipe.recipe_section(42, "garden plant list", code_root=ROOT)
        self.assertNotIn("How to reproduce", section)

    def test_an_earlier_recipe_is_replaced_and_a_new_one_goes_before_the_footer(self):
        section = dev_recipe.recipe_section(42, "new checks", code_root=ROOT)
        body = "Closes #1.\n\n%s\nAN-EARLIER-RECIPE\n%s\n\n%s" % (dev_recipe.START, dev_recipe.END, FOOTER)
        replaced = dev_recipe.with_section(body, section)
        self.assertNotIn("AN-EARLIER-RECIPE", replaced)
        self.assertEqual(replaced.count(dev_recipe.START), 1)
        inserted = dev_recipe.with_section("Closes #1.\n\n" + FOOTER, section)
        self.assertLess(inserted.index(dev_recipe.START), inserted.index(FOOTER))

    def test_the_try_line_has_its_comment_on_the_line_before_it(self):
        """#315: comments on their own line, never after a command."""
        section = dev_recipe.recipe_section(42, "checks", code_root=ROOT)
        self.assertIn("# sets up, then opens the try shell\ngarden dev try 42\n", section)

        empty = dev_recipe.recipe_section(42, "checks", empty=True, code_root=ROOT)
        self.assertIn("# sets up, then opens the try shell\ngarden dev try 42 --empty\n", empty)

    def test_steps_to_reproduce_replace_the_whole_of_the_templates_step_zero(self):
        """#315: the template's step 0 has an Expect after its code block; none of it is left behind."""
        section = dev_recipe.recipe_section(42, "checks", reproduce="garden x", code_root=ROOT)
        self.assertNotIn("what happens today", section)

        without = dev_recipe.recipe_section(42, "checks", code_root=ROOT)
        self.assertNotIn("what happens today", without)
        self.assertIn("**1. Set up**", without)

    def test_a_pr_that_changes_docs_gets_the_steps_to_inspect_them(self):
        """#326: the pages it changes, what it takes out and puts in, the whole diff, and the Usage pages rebuilt."""
        section = dev_recipe.recipe_section(42, "checks", code_root=ROOT,
                                            changed_paths=["garden/plant.py", "docs/app/install.md"])

        self.assertIn("what this PR changes in `docs/`", section)
        self.assertIn("> `docs/app/install.md`<br>", section)
        self.assertNotIn("garden/plant.py", section)
        for command in ("git diff --stat origin/master...HEAD -- docs/", "| grep '^-[^-]'", "| grep '^+[^+]'",
                        "garden docs rebuild", "git status --short docs/"):
            self.assertIn(command, section)

        self.assertLess(section.index("checks"), section.index("what this PR changes"))
        self.assertLess(section.index("what this PR changes"), section.index("**3. Clean up"))

    def test_the_steps_compare_with_the_branch_the_pr_merges_into(self):
        """@hesco, 2026-12-18: CLI work merges into cli_client, API and desktop work into desktop_client."""
        section = dev_recipe.recipe_section(42, "checks", code_root=ROOT, changed_paths=["docs/app/install.md"],
                                            base="cli_client")

        self.assertIn("git fetch origin cli_client", section)
        self.assertIn("git diff --stat origin/cli_client...HEAD -- docs/", section)
        self.assertNotIn("master...HEAD", section)

    def test_a_pr_that_changes_no_docs_gets_no_such_steps(self):
        section = dev_recipe.recipe_section(42, "checks", code_root=ROOT, changed_paths=["garden/plant.py"])

        self.assertNotIn("what this PR changes in `docs/`", section)


if __name__ == "__main__":
    unittest.main()
