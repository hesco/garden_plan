# Privacy: what garden sends, when, and to whom

garden keeps your garden on your own computer. It has no account, no analytics, no tracking and no advertising
identifier, and it sends no crash reports. It talks to other computers only in the cases listed below.

Most of them happen only when you ask. Two happen without a separate request, and each can be turned off: the
upgrade check, and the desktop app's update check. From the first beta, garden asks your permission for these when
you set it up. If you say no, it checks only when you ask. Now and then it reminds you that it can, without contacting anyone:
after a week, then two weeks, a month, two months, and every three months after that, until you say not to remind you
again (#465, #152).

This page covers garden's command line, its desktop app and its phone app. The website garden.yourmessagedelivered.com
is a separate service, with a policy of its own.

## What stays on your computer

- **Your garden:** plantings, harvests, notes, settings, seed records and photos, in the garden's folder.
- **The desktop app's pages.** The window shows pages that garden serves to itself, at `127.0.0.1`, an address no
  other computer can reach.
- **Who made a change.** garden writes your name (your full name, or your login) and an email (the one your system
  sets, else `login@computer-name`) into your garden's own history, as git does. You can change them. They leave your
  computer only if you send that history somewhere yourself.

## When garden contacts other computers

| What | When | Sends | To | Turn it off |
| --- | --- | --- | --- | --- |
| Check for a newer version of garden | `garden doctor`, at most once a day by default (from the first beta: only if you agreed at `garden init`, #465); `garden upgrade check` when you run it | your computer's network address, and garden's name and project page as its User-Agent | GitHub (`api.github.com`; `www.githubstatus.com` only when GitHub doesn't answer), or, for a git checkout, its own `origin` | `garden config set upgrade.check_frequency manually` (check only when asked) or `never` (never check or ask) |
| Check for a newer desktop app, and install it if you agree | each time the desktop app starts, if you agreed at its first run; if you didn't, only when you accept one of its occasional reminders (from the first beta, #152) | your computer's network address, and the app's version | the project's download site | a setting in the app (#152) |
| Download a new version | `garden upgrade`, or when you accept the desktop app's offer | your computer's network address | GitHub releases, or the project's download site | don't accept the offer |
| Read a seed vendor's product page | `garden seed fetch` or `garden seed add`, with the page's address you give | your computer's network address, and garden's name as its User-Agent; robots.txt is respected | that vendor's site | use `--html` with a page you saved from your browser: then nothing is sent |
| Fetch a plant photo | `garden images add` or `garden images fetch`, when you run them | your computer's network address, and garden's name | Wikimedia Commons (`commons.wikimedia.org`, `upload.wikimedia.org`) | don't run them |
| Build the postal-code tables | `garden site build`, when you run it (the packages ship these tables already built) | your computer's network address, and garden's name | PRISM at Oregon State University, the U.S. Census Bureau, NOAA (on Amazon Web Services) | don't run it |
| Find your desktop from the phone app | when you open "Sync desktop with phone" | one ordinary web request to each address of your own home network, on the sync port | computers on your home network only | don't open Sync |
| Open a link | when you click or tap one (a card's link, Shop, Download) | what any web browser sends | the link's site, in your browser | don't click it |
| Tools for developing garden | `garden dev …`, when a developer runs them | what GitHub's API needs, with the developer's own GitHub sign-in | GitHub | for developers only |

A card shown below the plan, when a card feed is set (`garden config set ads.feed …`), comes from a file on your
computer. Showing it sends nothing. Only clicking its link does.

garden never sends your garden: its plantings, harvests, notes or settings. When you sync the phone with the desktop,
your log travels between your own devices on your home network, not to us.

## Third parties whose policies apply

- **GitHub**, where garden's code, releases and the upgrade check live:
  [GitHub General Privacy Statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
- **Microsoft WebView2**, on Windows. The desktop app's window uses Windows' own web view, which collects
  diagnostic data for Microsoft as Microsoft Edge does. Your Windows setting under Settings > Privacy & security >
  Diagnostics & feedback controls it:
  [Data and privacy in WebView2](https://learn.microsoft.com/microsoft-edge/webview2/concepts/data-privacy).
  On Linux the window uses WebKitGTK, which sends nothing of its own.
- **Seed vendors' sites**, when you fetch a page from one: that vendor's own privacy policy.
- **Wikimedia Commons**, for plant photos:
  [Wikimedia Foundation Privacy Policy](https://foundation.wikimedia.org/wiki/Policy:Privacy_policy).
- **Public data sources**, for `garden site build`: PRISM (Oregon State University), the U.S. Census Bureau and NOAA.

garden's other open-source components (Python, Tauri, matplotlib, pypdf, dulwich, Toga) send nothing by
themselves. Playwright starts a Chromium browser only when you ask `garden seed fetch` for it with `--browser`.

## Changes to this policy

Anything garden starts sending is added here before the release that sends it. The weather page (#456) is the next:
it will ask the National Weather Service and Open-Meteo for your site's forecast when you open it, and this page
will say so first.

The history of this page is in git: every change, when, and why.

## Questions

Ask in an issue on GitHub, or as [docs/app/feedback.md](feedback.md) says.

## Where it is in the code

For developers checking this page against garden: every module that opens a network connection, and what it's for.
`tests/acceptance/0463_privacy_policy.t` fails when a module that opens one isn't named here.

- `garden/upgrade.py`, `garden/upgrading.py`: the upgrade check, and downloading a new version
- `garden/webfetch.py`: reading a seed vendor's page, and Wikimedia Commons photos (through `garden/seed.py` and
  `garden/images.py`)
- `garden/sitedata.py`: the postal-code tables
- `garden/github.py`: the tools for developing garden
- `phone/src/garden_phone/discovery.py`: the phone app's search for your desktop on your home network
