# Install garden on Windows

[All the ways to install](install.md) · Next: [try garden out for the first time](getting_started.md)

## The desktop app (coming soon)

You need: Windows 10 or 11, 64-bit. Nothing else: the installer brings everything garden needs, Python included.
About 5 minutes.

The Windows installers are being built and tested now (#470). There will be two, which install the same app:

- the setup program (`Garden_…_x64-setup.exe`), for most people;
- the `.msi`, for those who install software across many computers.

Run the one you have. Windows may say it "protected your PC", because the installer isn't signed yet: choose
**More info**, then **Run anyway**, if you got the installer from the project. Then open **Garden** from the Start
menu: its first page offers a sample garden to explore, or makes your own.

The report prints its pages with Microsoft Edge, which Windows already has. Your gardens go in your Documents folder
(`Documents\garden_plans`).

To remove it later (your gardens stay): Settings, Apps, Installed apps, Garden, Uninstall.

## The command line (untested on Windows)

garden's command line is plain Python, and should run on Windows, but nobody has tried it yet. If you'd like to:
install [Python](https://www.python.org/downloads/) (3.9 or newer, with "Add python.exe to PATH" ticked) and
[Git](https://git-scm.com/download/win), then, in PowerShell:

```
git clone https://github.com/hesco/garden_plan.git
```

```
cd garden_plan
```

```
python -m venv .venv
```

```
.venv\Scripts\Activate.ps1
```

```
pip install -e . pypdf matplotlib
```

```
garden doctor
```

Whatever happens, please [tell us how it went](install.md): a report from Windows helps everyone who comes after you.
