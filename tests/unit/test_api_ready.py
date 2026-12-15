"""#145: every command's logic can be called by another client (the desktop app, #25; the hosted service, #103).

The rule (.claude/CLAUDE.md, "Direction: the garden API should be able to carry a GUI"): a command module's logic
lives in functions that take plain arguments and return data; `run(a, out)` only parses, calls and prints. The test
reads each command module's code (Python's ast, nothing is run) and checks:

1. No helper takes the argparse namespace (`a`, `args`): a GUI has no namespace to hand it.
2. No helper takes `out`, except a view helper named `print_*`, which prints data it was given, and a prompt helper,
   which asks through `cli.ask` / `cli.confirm`: those are the command line's own half, and a GUI draws its own.
3. No helper calls `print()` or `input()`.
4. `run()` does no SQL of its own: the queries belong in a module a GUI can call.

A module that breaks the rule is listed in KNOWN_EXCEPTIONS with its ticket. The test fails when a module not listed
breaks the rule, and when a listed one no longer does, so the list shrinks as the work is done.
"""
import ast
import os
import unittest

from garden import cli

GARDEN_PACKAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "garden")

NAMESPACE_PARAMETERS = {"a", "args"}
PROMPT_FUNCTIONS = {"ask", "confirm"}
SQL_METHODS = {"execute", "executemany", "executescript"}
FRAMEWORK_FUNCTIONS = {"run", "add_arguments"}

KNOWN_EXCEPTIONS = {
    "init": "#145: the questions are bound to the prompt loop; a GUI needs them as data",
    "config_set": "#145: change_site_settings and write_settings_only take the namespace and the output",
    "config_paths": "#145: print_one takes the namespace and calls print()",
    "seed_fetch": "#145: fetch() takes the namespace and writes through out as it goes",
    "seed_apply": "#145: apply() takes the namespace and writes through out as it goes",
    "log_import": "#145: run() queries the journal; the import functions take the namespace and the output",
    "dev_try": "#145: a developer tool for trying a pull request, not for a GUI; stays",
    "upgrade_check": "#145: setting(a) reads the channel from the namespace",
    "upgrade_backup": "#145: configured_backup_dir(a) reads the setting from the namespace",
    "upgrade_download": "#145: channel_setting(a) reads the setting from the namespace",
    "upgrade_install": "#145: failed(out, a) takes the namespace and the output",
}


def command_modules():
    """Every command module's name, as cli.TARGETS lists them."""
    for _help, module_names in cli.TARGETS.values():
        yield from module_names


def parsed_module(module_name):
    with open(os.path.join(GARDEN_PACKAGE, module_name + ".py"), encoding="utf-8") as source:
        return ast.parse(source.read())


def called_names(function):
    """The names a function calls: `print` for print(...), `ask` for cli.ask(...), `execute` for con.execute(...)."""
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            yield node.func.id
        elif isinstance(node.func, ast.Attribute):
            yield node.func.attr


def parameter_names(function):
    arguments = function.args
    return {parameter.arg for parameter in arguments.posonlyargs + arguments.args + arguments.kwonlyargs}


def helper_problems(function):
    """What, in one helper, keeps a GUI from calling it."""
    parameters = parameter_names(function)
    calls = set(called_names(function))

    is_view = function.name.startswith("print_")
    is_prompt = bool(calls & PROMPT_FUNCTIONS)
    problems = []

    if parameters & NAMESPACE_PARAMETERS and not is_prompt:
        problems.append("%s() takes the argparse namespace" % function.name)

    if "out" in parameters and not (is_view or is_prompt):
        problems.append("%s() takes out" % function.name)

    for builtin in sorted(calls & {"print", "input"}):
        problems.append("%s() calls %s()" % (function.name, builtin))

    return problems


def run_problems(function):
    """What, in run(), belongs in a function a GUI can call."""
    if set(called_names(function)) & SQL_METHODS:
        return ["run() does SQL of its own"]
    return []


def module_problems(module_name):
    problems = []
    for node in parsed_module(module_name).body:
        if not isinstance(node, ast.FunctionDef):
            continue
        if node.name == "run":
            problems.extend(run_problems(node))
        elif node.name not in FRAMEWORK_FUNCTIONS:
            problems.extend(helper_problems(node))
    return problems


class ApiReadyTest(unittest.TestCase):
    def test_every_command_module_keeps_its_logic_callable(self):
        for module_name in command_modules():
            if module_name in KNOWN_EXCEPTIONS:
                continue
            with self.subTest(module=module_name):
                self.assertEqual(module_problems(module_name), [],
                                 "garden/%s.py breaks #145's rule (see this test's docstring)" % module_name)

    def test_each_known_exception_still_breaks_the_rule(self):
        for module_name, reason in KNOWN_EXCEPTIONS.items():
            with self.subTest(module=module_name):
                self.assertTrue(module_problems(module_name),
                                "garden/%s.py now keeps the rule: remove it from KNOWN_EXCEPTIONS (%s)"
                                % (module_name, reason))

    def test_each_known_exception_names_a_command_module_and_a_ticket(self):
        modules = set(command_modules())
        for module_name, reason in KNOWN_EXCEPTIONS.items():
            with self.subTest(module=module_name):
                self.assertIn(module_name, modules)
                self.assertRegex(reason, r"^#\d+: ")

    def test_the_rule_catches_what_it_should(self):
        source = '''
def run(a, out):
    con.execute("SELECT 1")
def from_namespace(a): return a.year
def writes(out): out("x")
def print_rows(out, rows): out(rows)
def asks(a, out): return cli.ask(a, "Year", 2027)
def shouts(): print("x")
def plain(year): return year
'''
        functions = {node.name: node for node in ast.parse(source).body}
        self.assertEqual(run_problems(functions["run"]), ["run() does SQL of its own"])
        self.assertEqual(helper_problems(functions["from_namespace"]), ["from_namespace() takes the argparse namespace"])
        self.assertEqual(helper_problems(functions["writes"]), ["writes() takes out"])
        self.assertEqual(helper_problems(functions["print_rows"]), [])
        self.assertEqual(helper_problems(functions["asks"]), [])
        self.assertEqual(helper_problems(functions["shouts"]), ["shouts() calls print()"])
        self.assertEqual(helper_problems(functions["plain"]), [])


if __name__ == "__main__":
    unittest.main()
