# Install garden on Debian, Ubuntu, Linux Mint and others (.deb)

[All the ways to install](install.md) · Next: [try garden out for the first time](getting_started.md)

For Debian and the systems built on it: Ubuntu, Linux Mint, Pop!_OS, elementary OS and others: the desktop app,
from its .deb package. The command line comes [with git](install_git.md).

## The desktop app (.deb)

You need: a 64-bit PC (amd64) and Debian 13, Ubuntu 24.04 or newer, or a system built on them. About 5 minutes.

While the desktop app is in beta, its package is shared with testers directly; the first release puts it on the
project's releases page. Install it with apt, not dpkg, so the libraries it needs come with it. From the folder
you saved it in (its name is like `Garden_0.89.8_amd64.deb`):

```
sudo apt install ./Garden_*_amd64.deb
```

Then open **Garden** from your applications menu (or run `garden-desktop`): its first page offers a sample garden to explore, or makes your own.

If the app was installed with `dpkg -i` and says a library is missing (such as dulwich, for the plan's history),
this fetches what's missing and finishes the install:

```
sudo apt -f install
```

To remove it later (your gardens stay, in Documents/garden_plans):

```
sudo apt remove garden
```

## The command line

To use garden in a terminal as well, or instead: [Installing with git](install_git.md).
