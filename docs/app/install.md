# Install garden

[Back to the README](../../README.md) · Next: [try garden out for the first time](getting_started.md)

What to know before you start, whatever your computer. Then pick yours, below.

**Two ways to run garden, the same gardens.** The desktop app is a window of its own: plan, journal, reports, all
by mouse and keyboard. The command line (`garden`, in a terminal) does everything the app does, and more, for those
who like a terminal. Both read and write the same gardens, so you can have both and use either.

**The desktop app is in beta.** It's being tested on Linux and Windows for Christmas 2026. While it's in beta, its
packages are shared with testers directly; the first release puts them on the project's releases page.

**Your gardens stay on your computer,** in your Documents folder (`Documents/garden_plans`), one folder each.
garden reaches the internet only when you ask it to (a seed vendor's page, the postal-code tables, a check for a new
version); [privacy.md](privacy.md) lists each time, and how to say no.

**Postal-code tables (optional).** A postal code suggests your zone and frost dates, from tables of about 60 MB that
garden builds once (`garden site build`, needs the internet). Without them, garden asks you for your zone and frost
dates instead.

**Another program called garden?** Other programs answer to `garden` too. This one always answers to `garden-plan`
as well; [When another program is also called garden](different_garden_installed.md) says how to keep both.

**Tell us how it went.** Whether garden works on your computer or not, the
[Works on my platform](https://github.com/hesco/garden_plan/issues/new?template=4_works_on_my_platform.yml) form says
so, with `garden doctor --report` pasted in (the desktop app fills it in for you: Reports, Health, then Tell us it
works). Each report tells others where garden runs.

**Upgrading later:** `garden upgrade check` says whether a newer version is out, and `garden upgrade backup` saves your
garden first.

## Choose your computer

- **Windows 10 and 11:** [Install garden on Windows](install_windows.md): the desktop app's installer (coming soon)
- **macOS:** [Install garden on a Mac, with VirtualBox](install_macos.md): garden in a Linux virtual machine, until a
  Mac app of its own
- **Linux:**
  - [Debian, Ubuntu, Linux Mint and others (.deb)](install_debian.md): the desktop app, or the command line
  - [Fedora, RHEL, openSUSE and others (.rpm)](install_rpm.md): the command line now; the desktop app's .rpm (coming
    soon)
