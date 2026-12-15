"""`garden gardens open NAME`: open a garden in this shell (#211).

A program can't change the shell that runs it, so opening goes through a small shell function: add
`eval "$(garden gardens shell-init)"` to ~/.bashrc (or ~/.zshrc) once, and `garden gardens open backyard` then works
on the backyard from almost any folder in that shell, with `(garden:backyard)` in the prompt. The exceptions: inside
another garden's folder, that garden is still used; so are --data-dir and GARDEN_HOME (`garden gardens which` says
which garden, and why). Without the function, this prints how to open it by hand. `--default` makes it the default
for every shell instead."""
from . import gardens
from .cli import OK

TARGET, NAME, HELP = "gardens", "open", "work on this garden in this shell, from almost any folder (or --default: every shell)"


def add_arguments(p):
    p.add_argument("name", metavar="NAME", help="a garden from garden gardens list")
    p.add_argument("--default", action="store_true", help="make it the default for every shell instead")
    p.add_argument("--shell", action="store_true", help="print only the shell lines (what shell-init's function runs)")


def run(a, out):
    if a.default:
        folder = gardens.make_default(a.name)
        out.info("ok    %s is your default garden: every shell uses it when nothing else says which (%s)."
                 % (a.name, folder))
        return OK
    lines = gardens.open_commands(a.name)
    if a.shell:
        print("\n".join(lines))
        return OK
    out.info(gardens.function_missing_advice(a.name))
    return OK
