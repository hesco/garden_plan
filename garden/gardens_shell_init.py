"""`garden gardens shell-init`: the shell function that lets `garden gardens open NAME` open a garden in this shell
(#211). Add once to ~/.bashrc or ~/.zshrc:

    eval "$(garden gardens shell-init)"

(`garden gardens shell-init --install` adds it for you, asking first.) Then `garden gardens open backyard` works on the backyard from any folder in that shell, and the prompt starts
`(garden:backyard)` (GARDEN_PROMPT=no leaves the prompt alone). `garden gardens close` closes it."""
from . import gardens
from .cli import NOTHING, OK, confirm

TARGET, NAME, HELP = "gardens", "shell-init", "the shell function behind garden gardens open (for ~/.bashrc)"


def add_arguments(p):
    p.add_argument("--install", action="store_true",
                   help="add the line to your ~/.bashrc (or ~/.zshrc, for zsh) once, asking first")


def run(a, out):
    if not a.install:
        print(gardens.shell_function(), end="")
        return OK
    path = gardens.rc_file()
    if gardens.rc_has_line(path):
        out.info("ok    %s already has it. In a shell started before it: source %s" % (path, path))
        return OK
    if not confirm(a, out, "Add `%s` to %s" % (gardens.RC_LINE, path)):
        return NOTHING
    gardens.install_rc_line(path)
    out.info("ok    added to %s. Now: source %s (or open a new terminal), then garden gardens open NAME." % (path, path))
    return OK
