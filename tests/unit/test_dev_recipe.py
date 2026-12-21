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



class LayoutTest(unittest.TestCase):
    """#447 (@hesco, 2026-12-20 20:49): no comments in a code block; one command per block."""

    def test_the_try_line_is_alone_in_its_block_with_its_words_above_it(self):
        section = dev_recipe.recipe_section(42, "checks", code_root=ROOT)
        self.assertIn("Set up, then open the try shell:\n\n```\ngarden dev try 42\n```", section)
        empty = dev_recipe.recipe_section(42, "checks", empty=True, code_root=ROOT)
        self.assertIn("```\ngarden dev try 42 --empty\n```", empty)

    def test_no_code_block_of_a_filled_in_recipe_holds_a_comment(self):
        section = dev_recipe.recipe_section(42, "garden plant list", reproduce="garden x", code_root=ROOT)
        self.assertEqual([], [command for _, command in dev_recipe.commands_in(section) if command.startswith("#")])

    def test_steps_to_reproduce_replace_all_of_the_templates_step_zero(self):
        section = dev_recipe.recipe_section(42, "checks", reproduce="garden x", code_root=ROOT)
        self.assertNotIn("what happens today", section)


class ClientBranchTest(unittest.TestCase):
    """#447: a recipe never changes master or a client branch in @hesco's checkout."""

    def test_a_merge_on_the_branch_youre_on_is_flagged(self):
        steps = "On `cli_client`:\n\n```\ngit merge origin/master\n```\n"
        self.assertEqual([(4, "git merge origin/master")], dev_recipe.client_branch_hazards(steps))

    def test_the_same_merge_on_a_throwaway_branch_is_not(self):
        steps = ("```\ngit checkout cli_client && git pull origin cli_client --tags\n"
                 "git checkout -b pull423-throw-me-away\ngit merge origin/master\ngit merge --abort\n"
                 "git checkout cli_client\ngit branch -D pull423-throw-me-away\n```\n")
        self.assertEqual([], dev_recipe.client_branch_hazards(steps))

    def test_back_on_a_client_branch_a_reset_is_flagged_again(self):
        steps = "```\ngit switch -c mine\ngit reset --hard HEAD~1\ngit checkout master\ngit reset --hard HEAD~1\n```\n"
        self.assertEqual([(5, "git reset --hard HEAD~1")], dev_recipe.client_branch_hazards(steps))

    def test_git_inside_another_commands_text_is_left_alone(self):
        steps = "```\nprintf 'git merge origin/master\\n' > /tmp/steps.md\ncd x && git merge origin/master\n```\n"
        self.assertEqual([(3, "cd x && git merge origin/master")], dev_recipe.client_branch_hazards(steps))

    def test_text_outside_code_blocks_and_reading_commands_are_left_alone(self):
        steps = "Then git merge it by hand (prose).\n\n```\ngit log --oneline -3\ngit diff --stat origin/master\n```\n"
        self.assertEqual([], dev_recipe.client_branch_hazards(steps))

    def test_merge_base_only_reads(self):
        steps = "```\ngit merge-base --is-ancestor origin/master origin/b && echo \"master is in\" || echo \"NOT in\"\n```\n"
        self.assertEqual([], dev_recipe.client_branch_hazards(steps))


if __name__ == "__main__":
    unittest.main()
