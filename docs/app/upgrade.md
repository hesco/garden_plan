# Upgrading garden

garden is young, and it gets better every few weeks. This page answers what everyone asks before an upgrade, then
points you to a short recipe for the way you installed it.

The current version of this page, kept up to date as the project settles its details, is on the project's site:
[https://yourmessagedelivered.com/garden/upgrade](https://yourmessagedelivered.com/garden/upgrade). Where the two differ, the site is right.

In the window, **Garden → Upgrade** (Alt-G U) shows this page under a form that checks for a newer version. From the
command line, `garden upgrade check` does the same.

## What happens to my gardens?

Nothing. Your gardens live in their own folder, `Documents/garden_plans`, one folder each, apart from the program.
An upgrade replaces the program and leaves that folder alone. When a newer version needs to change how a garden is
stored, it does that the first time it opens the garden, and keeps your own changes.

Still, a copy before an upgrade costs a minute:

- In the window: **Garden → History**, type a note such as "before upgrading", and click **Keep a snapshot now**.
  **Restore** on that row brings the plan back.
- From the command line: `garden upgrade backup` copies the database and archives the garden's text outside the
  garden, in `~/.backups/garden/`. `garden upgrade install` does this by itself before it upgrades.
- Or copy the `Documents/garden_plans` folder somewhere safe.

## Why isn't garden signed?

Signing tells your computer who made a program. It costs money and paperwork that this project hasn't taken on yet,
so for now:

- On Windows, the first time you run a new installer, Windows may say "Windows protected your PC". Click
  **More info**, then **Run anyway**.
- The Debian package isn't in an apt repository yet, so you install each new version from the file you download.

Download garden only from the project's own pages: the download page, or the releases on GitHub. Signing is on the
list for a later release.

## How do I know which version I have?

The Upgrade page says so at the top. From the command line, `garden --version`.

## Will garden upgrade itself?

Not yet. Today it tells you when a newer version is out, and these recipes take you through the rest. An upgrade from
inside the window, with the backup done for you, is planned (#152).

## The recipe for your garden

- [The command line](upgrade/cli.md), on any computer
- The desktop app: [Windows](upgrade/desktop/windows.md), [Mac](upgrade/desktop/mac.md),
  [Linux](upgrade/desktop/linux.md)
- The phone apps: [Android](upgrade/phone/android.md), [iPhone](upgrade/phone/ios.md)

Something went wrong, or the recipe didn't match what you saw? [Tell us](feedback.md): that's how these pages get
better.
