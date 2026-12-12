"""`garden gardens close`: close the garden open in this shell (#211); the default, or the folder you're in, is used
again. Through the shell function (`garden gardens shell-init`), like `open`."""
from . import gardens
from .cli import OK

TARGET, NAME, HELP = "gardens", "close", "close the garden open in this shell"


def add_arguments(p):
    p.add_argument("--shell", action="store_true", help="print only the shell lines (what shell-init's function runs)")


def run(a, out):
    if a.shell:
        print("\n".join(gardens.close_commands()))
        return OK
    out.info("To close it in this shell, run:\n  eval \"$(garden gardens close --shell)\"\n"
             "(with garden gardens shell-init in your ~/.bashrc, `garden gardens close` does it)")
    return OK
