"""garden dev recipe warns when the checks repeat what the template does: Set up's `garden dev try N`, or step 3's
`exit` and `garden dev try --clean` (#535)."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from garden import dev_recipe


def blocks(*commands):
    return "\n".join("```\n%s\n```\n" % command for command in commands)


class TemplateRepeatsTest(unittest.TestCase):
    def test_opening_the_try_again_is_named_with_its_line(self):
        warnings = dev_recipe.template_repeat_warnings(blocks("garden dev try 529", "prove tests/acceptance/x.t"))

        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith("WARN line 2: `garden dev try 529` repeats Set up"))

    def test_leaving_or_cleaning_up_is_named_with_its_line(self):
        warnings = dev_recipe.template_repeat_warnings(blocks("prove x.t", "exit", "garden dev try --clean"))

        self.assertEqual([warning.split(":")[0] for warning in warnings], ["WARN line 6", "WARN line 10"])
        self.assertIn("repeats the template's step 3", warnings[0])

    def test_checks_that_do_neither_get_no_warning(self):
        checks = blocks("cd \"$GARDEN_TRY_FOLDER/code\"", "prove x.t", "pkill -f 'garden serve --port 8800'",
                        "garden dev try --help")

        self.assertEqual(dev_recipe.template_repeat_warnings(checks), [])


if __name__ == "__main__":
    unittest.main()
