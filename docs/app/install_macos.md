# Install garden on a Mac, with VirtualBox

[All the ways to install](install.md) · Next: [try garden out for the first time](getting_started.md)

garden has no Mac app of its own yet (it's planned: [docs/dev/Package.md](../dev/Package.md)). Until then, run it in
a Linux virtual machine: a Linux computer in a window on your Mac, made with
[VirtualBox](https://www.virtualbox.org/), free from Oracle. About an hour, most of it installing Linux.

## 1. Which Mac do you have?

Apple menu, **About This Mac**:

- **Chip: Apple M1, M2, M3 …** — an Apple silicon Mac.
- **Processor: Intel …** — an Intel Mac.

It matters: VirtualBox on an Apple silicon Mac runs only Linux built for Arm (arm64), not for PCs (amd64), and
garden's desktop package is built for PCs.

## 2. Install VirtualBox

From [virtualbox.org's downloads](https://www.virtualbox.org/wiki/Downloads), the package for your Mac: Intel, or
Apple silicon (VirtualBox 7.1 or newer). Open it and run the installer.

## 3. Make a Debian virtual machine

Download Debian's installer from [debian.org](https://www.debian.org/distrib/): **amd64** for an Intel Mac, **arm64**
for an Apple silicon Mac. In VirtualBox, **New**, choose that file, and give the machine 2 CPUs, 4 GB of memory and
25 GB of disk. Install Debian with a desktop (GNOME, KDE or Xfce).

On an Apple silicon Mac: Oracle lists Oracle Linux, Red Hat Enterprise Linux and CentOS Stream as the Arm guests it
supports. Debian for arm64 isn't on that list, and we haven't tried it yet. If Debian won't install, those are the
ones to try, with the [.rpm page](install_rpm.md) in place of the Debian one below.

## 4. Install garden in it

In the virtual machine, follow [the Debian page](install_debian.md):

- **Intel Mac:** the desktop app's .deb, or the command line, or both.
- **Apple silicon Mac:** the command line, [with git](install_git.md) (the .deb is for PCs only, for now). Then
  `garden serve` shows the same pages as the desktop app, in the virtual machine's web browser.

Your gardens live in the virtual machine's Documents folder. VirtualBox's shared folders (Devices, Shared Folders)
can show a folder of your Mac there, to keep copies on the Mac too.

The command line also runs on macOS itself, without a virtual machine (untested so far):
[Installing with git](install_git.md).

Whatever happens, please [tell us how it went](install.md): which Mac, which Linux, and what worked.
