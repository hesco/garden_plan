"""`garden gardens shell-init`: the shell function that lets `garden gardens open NAME` open a garden in this shell
(#211). Add once to ~/.bashrc or ~/.zshrc:

    eval "$(garden gardens shell-init)"

(`garden gardens shell-init --install` adds it for you, asking first; run as
`eval "$(garden gardens shell-init --install)"` it also loads the function into the shell you're in, so there's no
`source ~/.bashrc` step: a program can't change the shell that started it, but the shell can run what it prints.)
Then `garden gardens open backyard` works on the backyard from any folder in that shell, and the prompt starts
`(garden:backyard)` (GARDEN_PROMPT=no leaves the prompt alone). `garden gardens close` closes it."""
import sys

from . import gardens
from .cli import NOTHING, OK, confirm

TARGET, NAME, HELP = "gardens", "shell-init", "the shell function behind garden gardens open (for ~/.bashrc)"


def add_arguments(p):
    p.add_argument("--install", action="store_true",
                   help="add the line to your ~/.bashrc (or ~/.zshrc, for zsh) once, asking first; "
                        'as eval "$(garden gardens shell-init --install)" it loads it into this shell too')


def run(a, out):
    if not a.install:
        print(gardens.shell_function(), end="")
        return OK

    loading_here = not sys.stdout.isatty()   # under eval "$(...)": stdout is for the shell, messages go to stderr
    say = (lambda text: print(text, file=sys.stderr)) if loading_here else out.info
    path = gardens.rc_file()

    if gardens.rc_has_line(path):
        say("ok    %s already has it." % path + (" Loaded in this shell too." if loading_here
                                                 else " In a shell started before it: source %s" % path))
    elif confirm(a, out, "Add `%s` to %s" % (gardens.RC_LINE, path)):
        gardens.install_rc_line(path)
        say("ok    added to %s. " % path + ("Loaded in this shell too: garden gardens open NAME." if loading_here
                                           else "Now: source %s (or open a new terminal), then garden gardens open NAME."
                                           % path))
    else:
        return NOTHING

    if loading_here:
        print(gardens.shell_function(), end="")
    return OK
