# Installing garden with git

[All the ways to install](install.md) · Next: [try garden out for the first time](getting_started.md)

The command line (`garden`, in a terminal), from garden's own source: for those who like a terminal, who want to
follow garden's newest changes, or whose computer has no package yet. It reads and writes the same gardens as the
desktop app, so you can have both.

You need: Python 3.9 or newer and git. No office suite. About 15 minutes. Tested on Debian and Ubuntu; other Linux,
macOS and Windows should work, and a report from yours helps (see the end of this page).

## 1. Check for a different garden

Other programs are called `garden` too (a DevOps tool, a git tool, a game). Ask the shell, without running it:

```
type -a garden
```

Expect, when nothing else is called garden:
> `bash: type: garden: not found`<br>

If it lists a path, read [When another program is also called garden](different_garden_installed.md) first: it says
how to tell which program that is, and how to keep both. This garden always answers to `garden-plan` too.

## 2. What garden needs from your system

Debian, Ubuntu, Linux Mint and others built on them (garden then uses Debian's own pypdf, matplotlib and dulwich):

```
sudo apt install git python3-venv python3-pypdf python3-matplotlib python3-dulwich
```

Fedora, RHEL and CentOS Stream:

```
sudo dnf install git python3
```

openSUSE:

```
sudo zypper install git python3
```

macOS: git comes with Apple's command line tools, which macOS offers to install the first time you type `git`.
Python 3.9 or newer comes from [python.org](https://www.python.org/downloads/) or Homebrew.

Windows: [Python](https://www.python.org/downloads/) (tick "Add python.exe to PATH") and
[Git](https://git-scm.com/download/win). Use PowerShell for the steps below, with `python` for `python3` and
`.venv\Scripts\Activate.ps1` to activate.

## 3. Get garden and install it

Get garden's source:

```
git clone https://github.com/hesco/garden_plan.git
```

```
cd garden_plan
```

Make a virtual environment for it. On Debian and the systems built on it, let it use the packages installed above:

```
python3 -m venv --system-site-packages .venv
```

Elsewhere, a plain one:

```
python3 -m venv .venv
```

Activate it (your prompt then starts with `(.venv)`):

```
. .venv/bin/activate
```

Install garden and the Python packages it uses (Textual, for `garden docs`; dulwich, for the plan's history):

```
pip install -e .
```

Outside Debian, also the two the report uses:

```
pip install pypdf matplotlib
```

The report prints its pages with Chromium. If Chromium or Google Chrome is already installed, garden uses it;
otherwise Playwright brings its own:

```
pip install playwright
```

```
playwright install chromium
```

Put `garden` and `garden-plan` on your PATH (in `~/.local/bin`), so a new terminal finds them:

```
garden doctor --fix-link
```

## 4. Check that garden runs this program

`garden doctor` lists what's installed: every line `ok`, or `WARN` with the fix. This line says which program
`garden` runs:

```
garden doctor | grep '`garden`'
```

Expect:
> `` ok    the garden command: `garden` on your PATH runs this program (/home/you/garden_plan/.venv/bin/garden) ``<br>

And what a terminal finds:

```
type -a garden
```

Expect, while the virtual environment is active, then what a new terminal runs:
> `garden is /home/you/garden_plan/.venv/bin/garden`<br>
> `garden is /home/you/.local/bin/garden`<br>

If another program already owns `garden`, `--fix-link` leaves it alone and links only `garden-plan`, and `garden
doctor` says so ("`garden` is left to another program"): use `garden-plan` in place of `garden` everywhere. That, a
`WARN` that names a different program, or another `garden` listed before `~/.local/bin/garden`: see
[When another program is also called garden](different_garden_installed.md).

## 5. The postal-code tables (optional)

Once, with the internet, about 60 MB to download and a few minutes. In the same terminal, with the virtual
environment still active, `garden` is this program; in a new terminal where another `garden` comes first, use
`garden-plan` instead.

```
garden site build
```

Then try the example site's postal code, or your own:

```
garden site lookup 66044
```

Expect its zone, latitude and frost dates. Without the tables, `garden init` asks for your zone and frost dates
instead (defaults: [the example site](getting_started.md#the-example-site), Lawrence, KS, 66044).

## The workbook (optional)

To plan in a spreadsheet too, `garden sheet build` makes one, with no office suite needed: open it in any program that
reads `.ods`, such as LibreOffice Calc. Excel gets its own export (#164).

## Tell us how it went

Whether garden works on your computer or not, please say so with the
[Works on my platform](https://github.com/hesco/garden_plan/issues/new?template=4_works_on_my_platform.yml) form:
paste what `garden doctor --report` prints (your platform, every version, the checks, and what you've tried; your
home folder shows as `~`), pick how it went, and press Create. A trouble you hit goes in an issue of its own
(Something broke, or Ticket).

## Upgrading later

`garden upgrade check` says whether a newer version is out, and `garden upgrade backup` saves your garden first.
