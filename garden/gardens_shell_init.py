"""`garden gardens shell-init`: the shell function that lets `garden gardens open NAME` open a garden in this shell
(#211). Add once to ~/.bashrc or ~/.zshrc:

    eval "$(garden gardens shell-init)"

Then `garden gardens open backyard` works on the backyard from any folder in that shell, and the prompt starts
`(garden:backyard)` (GARDEN_PROMPT=no leaves the prompt alone). `garden gardens close` closes it."""
from . import gardens
from .cli import OK

TARGET, NAME, HELP = "gardens", "shell-init", "the shell function behind garden gardens open (for ~/.bashrc)"


def add_arguments(p):
    pass


def run(a, out):
    print(gardens.shell_function(), end="")
    return OK
