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

**This garden always answers to a second name, `garden-plan`, and gives the other program a wide berth.** The
package is named `garden-plan` (on PyPI and in Debian), and installing it puts both `garden` and `garden-plan` in its
virtualenv. When `garden doctor --fix-link` (or `garden init`) puts the command on your PATH, it looks first: if
someone else's `garden` is installed, it leaves that name alone and links only `garden-plan` (into `~/.local/bin`),
so your other program keeps working exactly as before. Every command in these pages then works with `garden` read as
`garden-plan`: `garden-plan site build`, `garden-plan init backyard`, `garden-plan doctor`.

**Find out before you install, without running the other one.** Don't type `garden` to see what it is: it might be
the game. Ask the shell where it is, and look at the file instead. If `type -a garden` finds nothing, nothing else is
called `garden` and you can install as usual. If it lists a path, the table above names the usual suspects:

```
type -a garden
```

Expect, when nothing else is called garden (install as usual):
> `bash: type: garden: not found`<br>

or a different garden's path (here Garden.io's, from the table):
> `garden is /home/you/.garden/bin/garden`<br>

Then look at that file, without running it:

```
ls -l "$(command -v garden)"
```

```
file "$(command -v garden)"
```

On Debian, the package that installed it, if any:

```
dpkg -S "$(command -v garden)"
```

Expect, for the game:
> `garden-of-coloured-lights: /usr/games/garden`<br>

**While you install, the order takes care of itself; later, it may not.** The install steps activate garden's
virtualenv (`. .venv/bin/activate`), which puts its folder first on PATH, so `garden doctor --fix-link` and
`garden site build` reach this program even with another `garden` installed. That's the trap. Open a new terminal
tomorrow, without the virtualenv, and `garden` is the other program: use `garden-plan` there (the link `--fix-link`
made). `garden doctor` finds the other program without running it, and says which names are whose:

```
garden doctor | grep '`garden'
```

Expect:
> `` ok    the garden command: `garden` is left to another program, /home/you/.garden/bin/garden (Garden.io's DevOps command); this garden answers to `garden-plan` (docs/app/different_garden_installed.md) ``<br>
> `ok    the garden command: /home/you/.local/bin/garden-plan links to this program`<br>

The order a terminal uses (the first one runs):

```
type -a garden
```

Expect, while the virtualenv is active, then the other program, which a new terminal runs:
> `garden is /home/you/garden_plan/.venv/bin/garden`<br>
> `garden is /home/you/.garden/bin/garden`<br>

(A line `garden is a function` at the top is from `garden gardens shell-init`: it hands each command to the first
`garden` program after it. With another program called `garden`, set the function up as `garden-plan` instead.)

**What we recommend.** If you use the other program, keep it, and use `garden-plan` for this one: that's what
`garden doctor --fix-link` sets up when it finds the other `garden`, and `garden doctor` says so with an `ok`. For
`garden-plan gardens open` (a garden per terminal, named in the prompt), set up its shell function under the same
name, `eval "$(garden-plan gardens shell-init --install)"`; it defines `garden-plan`, never `garden`. If you don't use
the other program, remove it (the table above), run `hash -r` or open a new terminal, and then `garden doctor
--fix-link` links `garden` too. And if you'd rather type `garden` for this one while keeping the other, put this
garden's link first yourself: link it (`ln -s ~/garden_plan/.venv/bin/garden ~/.local/bin/garden`), and add
`export PATH="$HOME/.local/bin:$PATH"` as the last line of `~/.bashrc` (or `~/.zshrc`), after whatever added the
other one's folder; the other program still works by its full path (`~/.garden/bin/garden`). Whichever you choose,
check with `garden-plan doctor`: the garden command's lines should all say `ok`.

**A different `garden` we haven't listed,** or a way around this that we've missed? Please
[tell us](feedback.md). The name is tracked in #220 (the package's name) and #224 (this page).
