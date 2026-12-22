# Install garden on Fedora, RHEL, openSUSE and others (.rpm)

[All the ways to install](install.md) · Next: [try garden out for the first time](getting_started.md)

## The desktop app (coming soon)

The desktop app's .rpm isn't built yet. Until it is, use the command line below; it reads and writes the same
gardens the desktop app will.

## The command line, from source (untested here)

garden's command line is plain Python and should run on any Linux, but it's tested on Debian and Ubuntu only. You
need Python 3.9 or newer and git. About 15 minutes.

First, check that no other program is already called `garden` (see
[When another program is also called garden](different_garden_installed.md) if one is):

```
type -a garden
```

Install git and Python's virtual environments. Fedora, RHEL and CentOS Stream:

```
sudo dnf install git python3
```

openSUSE:

```
sudo zypper install git python3
```

Then, the same everywhere:

```
git clone https://github.com/hesco/garden_plan.git
```

```
cd garden_plan
```

```
python3 -m venv .venv
```

```
. .venv/bin/activate
```

```
pip install -e . pypdf matplotlib
```

```
garden doctor --fix-link
```

`garden doctor` lists what's installed: every line `ok`, or `WARN` with the fix. The rest (the postal-code tables,
printing the report, upgrading) is as on [the Debian page](install_debian.md), from "Check that garden runs this
program" on.

Whatever happens, please [tell us how it went](install.md): a report from your system helps everyone who comes after
you.
