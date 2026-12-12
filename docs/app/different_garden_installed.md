# When a different `garden` is installed

[Back to installing garden](install.md) · [The docs' index](README.md)

Other programs are called `garden` too, so your computer may already have one. The ones we know of:

| Program | Where it usually lives | How to remove it, if you don't use it |
|---|---|---|
| Garden.io, a DevOps tool for Kubernetes | `~/.garden/bin/garden` | `rm -rf ~/.garden`, and take `~/.garden/bin` out of PATH in `~/.bashrc` |
| The Rust `garden` for groups of git repositories (`garden-tools`) | `~/.cargo/bin/garden`, or Homebrew's folder | `cargo uninstall garden-tools`, or `brew uninstall garden` |
| Garden of Coloured Lights, a game in Debian and Ubuntu | `/usr/games/garden` | `sudo apt remove garden-of-coloured-lights` |

When a command is typed, the shell runs the first program of that name it finds on PATH. If the other `garden` comes
first, typing `garden init` runs that program, not this one. That's confusing at best: the game opens a window, and
the DevOps tool may act on whatever project folder you're in.

**This garden always answers to a second name too: `garden-plan`.** `garden-plan init`, `garden-plan doctor`, and
so on, work whichever `garden` comes first.

## Check before you install

Don't run an unknown `garden` to see what it is: it might be the game. Ask the shell where it is instead:

```
type -a garden
#   bash: type: garden: not found          <- nothing else is called garden: install as usual
```

If it lists a path, look at the file without running it:

```
type -a garden
#   garden is /home/you/.garden/bin/garden
ls -l "$(command -v garden)"; file "$(command -v garden)"
dpkg -S "$(command -v garden)" 2>/dev/null    # which Debian package installed it, if any
#   garden-of-coloured-lights: /usr/games/garden
```

The table above names the usual ones. Then pick one of the ways below, before or after you install.

## Check after you install

With the virtualenv active (`. .venv/bin/activate`), and after `garden doctor --fix-link`:

```
type -a garden
#   garden is /home/you/garden_plan/.venv/bin/garden       <- while the virtualenv is active
#   garden is /home/you/.local/bin/garden                  <- the link: what a new terminal runs
#   garden is /home/you/.garden/bin/garden                 <- a different garden, after ours: fine
garden doctor | grep '`garden`'
#   ok    the garden command: `garden` on your PATH runs this program (/home/you/garden_plan/.venv/bin/garden)
```

If the different `garden` comes **before** the link, `garden doctor` says so:

```
#   WARN  the garden command: in a new terminal (without this virtualenv), `garden` is a different program, not
#         this program: /home/you/.garden/bin/garden (Garden.io's DevOps command)
#         -> see docs/app/different_garden_installed.md; meanwhile `garden-plan` always runs this one (...)
```

Open a new terminal (without the virtualenv) and check again: `type -a garden` lists the order a new terminal uses.
A `garden` shell function at the top of that list (`garden is a function`) is this garden's, from
`garden gardens shell-init`: it calls the first `garden` program after it.

## What to do about it

Pick one:

1. **Remove the other one**, if you don't use it (the table above). Then `hash -r`, or open a new terminal.
2. **Put this garden first.** Add a line at the end of `~/.bashrc` (or `~/.zshrc`), after whatever added the other
   one's folder to PATH, so the link's folder comes first:
   ```
   export PATH="$HOME/.local/bin:$PATH"
   ```
   Then open a new terminal, and `type -a garden` lists `~/.local/bin/garden` first. The other program is still there
   under its full path (`~/.garden/bin/garden`, say).
3. **Keep `garden` for the other program, and use `garden-plan` for this one.** Every command works under that name,
   and so does everything in these pages with `garden` read as `garden-plan`. One exception: `garden gardens open`
   needs the shell function, which calls `garden`. Open a garden by hand instead:
   ```
   eval "$(garden-plan gardens open backyard --shell)"
   ```

Then check: `garden doctor` (or `garden-plan doctor`) says `ok` for the garden command.

Questions or a different `garden` we haven't listed: [offering feedback](feedback.md). Ticket: #224 (and #220, the
package's name).
