# Upgrading garden from the command line

For garden installed from its source, on Linux, a Mac or Windows. The site's version of this page is current:
[https://yourmessagedelivered.com/garden/upgrade/cli](https://yourmessagedelivered.com/garden/upgrade/cli).

## Is there a newer version?

```
garden upgrade check
```

It says which version you have, and the newest one with its release notes, or why it couldn't check.

## Upgrade

```
garden upgrade install
```

It backs up your garden first (`garden upgrade backup`, into `~/.backups/garden/`), switches to the new version,
then brings your garden along: it updates the database, brings in the project's newer shared data (keeping your own
changes, and listing them), and runs `garden doctor`. `--dry-run` shows what it would do.

Have more than one garden? Run `garden doctor` in each after the upgrade: the new version brings each garden along
the first time it opens it.

## Installed differently?

- **A git checkout with your own changes**, or on another branch: `garden upgrade install` leaves it alone and
  prints the git commands to do it yourself.
- **The Debian package**: upgrade it as the [Linux desktop recipe](desktop/linux.md) says.

More: `garden upgrade --help`, and [the upgrade commands in full](../Usage.garden.upgrade.md).

[Back to Upgrading garden](../upgrade.md)
