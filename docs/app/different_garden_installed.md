# When another program is also called `garden`

[Back to installing garden](install.md) · [Try garden out for the first time](getting_started.md) · [The docs' index](README.md)

Programs written by unrelated projects often share a short name, and a command line has room for only one program per
name. When you type `garden`, your shell looks through the folders listed in `PATH`, in order, and runs the first
program called `garden` it finds. It doesn't know or care which project made it. If another `garden` comes first,
every instruction in these pages (`garden init`, `garden site build`, `garden report build`) runs that program
instead of this one. You get confusing errors, a game window, or a DevOps tool acting on whatever folder you're in.
We know of three other programs called `garden`:

| Program | Where it usually lives | To remove it, if you don't use it |
|---|---|---|
| Garden.io, a DevOps tool for Kubernetes | `~/.garden/bin/garden` | `rm -rf ~/.garden`, and take `~/.garden/bin` out of PATH in `~/.bashrc` |
| The Rust `garden` for groups of git repositories (`garden-tools`) | `~/.cargo/bin/garden`, or Homebrew's folder | `cargo uninstall garden-tools`, or `brew uninstall garden` |
| Garden of Coloured Lights, a game in Debian and Ubuntu | `/usr/games/garden` | `sudo apt remove garden-of-coloured-lights` |

**This garden always answers to a second name, `garden-plan`.** The package is named `garden-plan` (on PyPI and in
Debian), and installing it puts both `garden` and `garden-plan` in its virtualenv. Every command in these pages works
with `garden` read as `garden-plan`: `garden-plan site build`, `garden-plan init backyard`, `garden-plan doctor`. So
whatever else you have installed, you can always reach this program by that name.

**Find out before you install, without running the other one.** Don't type `garden` to see what it is: it might be
the game. Ask the shell where it is, and look at the file instead. If `type -a garden` finds nothing, nothing else is
called `garden` and you can install as usual. If it lists a path, the table above names the usual suspects:

```
type -a garden
#   bash: type: garden: not found              <- nothing else is called garden: install as usual
#   garden is /home/you/.garden/bin/garden     <- or: a different garden (Garden.io's, from the table)
ls -l "$(command -v garden)"; file "$(command -v garden)"
dpkg -S "$(command -v garden)" 2>/dev/null     # the Debian package that installed it, if any
#   garden-of-coloured-lights: /usr/games/garden
```

**While you install, the order takes care of itself; later, it may not.** The install steps activate garden's
virtualenv (`. .venv/bin/activate`), which puts its folder first on PATH, so `garden doctor --fix-link` and
`garden site build` reach this program even with another `garden` installed. That's the trap. Open a new terminal
tomorrow, without the virtualenv, and `garden` means whichever comes first: `~/.local/bin/garden` (the link
`--fix-link` made to this program), or the other one. `garden doctor` checks both orders, and names a different
program it finds first, without running it:

```
garden doctor | grep '`garden`'
#   ok    the garden command: `garden` on your PATH runs this program (/home/you/garden_plan/.venv/bin/garden)
#   WARN  the garden command: in a new terminal (without this virtualenv), `garden` is a different program, not
#         this program: /home/you/.garden/bin/garden (Garden.io's DevOps command)
#         -> see docs/app/different_garden_installed.md; meanwhile `garden-plan` always runs this one (...)
type -a garden                                 # the order a terminal uses; the first one runs
#   garden is /home/you/garden_plan/.venv/bin/garden   <- while the virtualenv is active
#   garden is /home/you/.local/bin/garden              <- the link: what a new terminal runs, when it comes first
```

(A line `garden is a function` at the top is this garden's, from `garden gardens shell-init`: it hands each command
to the first `garden` program after it.)

**What we recommend, in order.** First, if you don't use the other program, remove it (the table above), then run
`hash -r` or open a new terminal. Second, if you use both, put this garden's folder first: add
`export PATH="$HOME/.local/bin:$PATH"` as the last line of `~/.bashrc` (or `~/.zshrc`), after whatever added the
other one's folder, and open a new terminal. The other program still works by its full path (`~/.garden/bin/garden`).
Third, if `garden` must stay the other program's, use `garden-plan` for this one. Everything works under that name
except `garden gardens open`, whose shell function calls `garden`: open a garden by hand instead, with
`eval "$(garden-plan gardens open backyard --shell)"`. Whichever you choose, check with `garden doctor` (or
`garden-plan doctor`): the garden command's lines should all say `ok`.

**A different `garden` we haven't listed,** or a way around this that we've missed? Please
[tell us](feedback.md). The name is tracked in #220 (the package's name) and #224 (this page).
