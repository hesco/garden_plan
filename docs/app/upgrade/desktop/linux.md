# Upgrading the desktop app on Linux

For the Debian package (Debian, Ubuntu, Mint and the like). The site's version of this page is current:
[https://yourmessagedelivered.com/garden/upgrade/desktop/linux](https://yourmessagedelivered.com/garden/upgrade/desktop/linux).

1. **Keep a snapshot** (optional, a minute): in garden, **Garden → History**, type "before upgrading", click
   **Keep a snapshot now**.
2. **Download the new `.deb`** from the project's download page.
3. **Close garden**: Ctrl-Q.
4. **Install it over the old one**, as root, from the folder you downloaded it to:

   ```
   apt install ./FILE.deb
   ```

   with the name of the file you downloaded in place of `FILE.deb`. Or open the file in your software installer
   (Discover, GNOME Software). apt replaces the version you have.
5. **Open garden.** **Garden → Upgrade** shows the new version at the top. Your gardens are as you left them.

garden isn't in an apt repository yet, so `apt upgrade` won't find new versions: the Upgrade page and the download
page tell you when there is one.

[Back to Upgrading garden](../../upgrade.md)
