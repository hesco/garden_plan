# Upgrading the desktop app on Windows

The site's version of this page is current: [https://yourmessagedelivered.com/garden/upgrade/desktop/windows](https://yourmessagedelivered.com/garden/upgrade/desktop/windows).

1. **Keep a snapshot** (optional, a minute): in garden, **Garden → History**, type "before upgrading", click
   **Keep a snapshot now**.
2. **Download the new installer** from the project's download page: the same kind you installed before, the setup
   program (`.exe`) or the `.msi`.
3. **Close garden**: Ctrl-Q.
4. **Run the new installer.** If Windows says "Windows protected your PC", click **More info**, then **Run anyway**
   (garden isn't signed yet: see [why](../../upgrade.md#why-isnt-garden-signed)). It replaces the version you have.
5. **Open garden.** **Garden → Upgrade** shows the new version at the top. Your gardens are as you left them.

If the installer offers to install a second copy instead of replacing the first, cancel it, uninstall the old garden
from **Settings → Apps**, and run the installer again. Your gardens are in `Documents\garden_plans` and aren't
touched by uninstalling.

[Back to Upgrading garden](../../upgrade.md)
