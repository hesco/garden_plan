# Privacy: what garden sends, when, and to whom

garden keeps your garden on your own computer. On its own, it has no account and no ad trackers, collects no
analytics about you or how you use garden, and sends no crash reports. It talks to other computers only in the cases
listed below.

Most of them happen only when you ask. A few happen without a separate request: the upgrade checks, fetching new ads,
and counting how often each ad was shown. The upgrade checks happen only if you agreed when you set garden up; if you
didn't, garden reminds you now and then that it can check, without contacting anyone (#465, #152).

This page covers garden's command line, its desktop app and its phone app. The website garden.yourmessagedelivered.com
is a separate service, with a policy of its own.

## What stays on your computer

- **Your garden:** plantings, harvests, notes, settings, seed records and photos, in the garden's folder.
- **The desktop app's pages.** The window shows pages that garden serves to itself, at `127.0.0.1`, an address no
  other computer can reach.
- **Who made a change.** garden writes your name (your full name, or your login) and an email (the one your system
  sets, else `login@computer-name`) into your garden's own history, as git does. You can change them. They leave your
  computer only if you send that history somewhere yourself.

## When the stand-alone garden contacts other computers

| What | When | Sends | To | Turn it off |
| --- | --- | --- | --- | --- |
| Check for a newer version of garden | `garden doctor`, at most once a day by default (from the first beta: only if you agreed at `garden init`, #465); `garden upgrade check` when you run it | your computer's network address, and garden's name and project page as its User-Agent | GitHub (`api.github.com`; `www.githubstatus.com` only when GitHub doesn't answer), or, for a git checkout, its own `origin` | `garden config set upgrade.check_frequency manually` (check only when asked) or `never` (never check or ask) |
| Check for a newer desktop app, and install it if you agree | each time the desktop app starts, if you agreed at its first run; if you didn't, only when you accept one of its occasional reminders (from the first beta, #152) | your computer's network address, and the app's version | the project's download site | a setting in the app (#152) |
| Download a new version | `garden upgrade`, or when you accept the desktop app's offer | your computer's network address | GitHub releases, or the project's download site | don't accept the offer |
| Read a seed vendor's product page | `garden seed fetch` or `garden seed add`, with the page's address you give | your computer's network address, and garden's name as its User-Agent; robots.txt is respected | that vendor's site | use `--html` with a page you saved from your browser: then nothing is sent |
| Fetch a plant photo | `garden images add` or `garden images fetch`, when you run them | your computer's network address, and garden's name | Wikimedia Commons (`commons.wikimedia.org`, `upload.wikimedia.org`) | don't run them |
| Build the postal-code tables | `garden site build`, when you run it (the packages ship these tables already built) | your computer's network address, and garden's name | PRISM at Oregon State University, the U.S. Census Bureau, NOAA (on Amazon Web Services) | don't run it |
| Find your desktop from the phone app | when you open "Sync desktop with phone" | one ordinary web request to each address of your own home network, on the sync port | computers on your home network only | don't open Sync |
| Fetch new ads | now and then, from the desktop and phone apps (when our ad service opens) | your network address and the app's version | our servers (garden.yourmessagedelivered.com) | see below |
| Count ad views | now and then, with the next fetch | how many times each ad was shown, and a random number the app made for itself, so the views can be counted by installation; nothing that identifies you | our servers | see below |
| Open a link | when you click or tap one (an ad, Shop, Download) | what any web browser sends | the link's site, in your browser | don't click it |
| Tools for developing garden | `garden dev …`, when a developer runs them | what GitHub's API needs, with the developer's own GitHub sign-in | GitHub | for developers only |

**Ads.** The desktop and phone apps show ads below the plan: for garden-plan, and for things a gardener may want.
The app keeps them on your computer and shows them in turn. They carry no ad trackers. Showing an ad sends nothing to
its advertiser; only clicking it opens the advertiser's site. To tell advertisers how often their ads are seen, the
app counts how many times it showed each one, and sends those counts to us with a random number it made for itself,
so we can count how many installations saw an ad. That number isn't linked to your name, your account or anything
else about you, and we report only totals to advertisers.

A subscription to our hosted services gives you the option to turn ads off. When ads are off, the app neither fetches
nor counts them.

garden never sends your garden: its plantings, harvests, notes or settings. When you sync the phone with the desktop,
your log travels between your own devices on your home network, not to us.

## Your garden installation as a client of our hosted services

We intend to develop hosted services to enhance the functionality of your garden-plan application. These services
will be made available as part of a paid subscription. To provide them, your desktop or phone installations will
communicate regularly with our servers. We will store a backup of your garden plan on our servers, so you can restore
it after a catastrophic loss in your own installation.

In addition to the cases in the previous section, when you use garden as a client of our hosted services, you consent,
by your use of those services, that garden may send information to our servers in these additional ways:

| What | When | Sends | To |
| --- | --- | --- | --- |
| Your subscription | when you subscribe, and now and then after, to confirm it's still current | your subscription's token, kept in garden's settings | our servers |
| Backups of your garden | regularly, while you're subscribed | your garden plan, its log and its settings | our servers |
| Restoring a backup | when you ask | your account's sign-in | our servers, which send your backup back |

A subscription's token unlocks the subscriber's options, among them turning ads off. When a subscription lapses, and a
grace period has passed, garden removes the token from its settings, and those options end: ads come back on, and
other features may be reduced.

Our website and hosted services are run by YMD Partners LLC, and its privacy policy applies to them:
[yourmessagedelivered.com/privacy_policy](https://www.yourmessagedelivered.com/privacy_policy). Where this page promises
more for garden itself (no ad trackers in the app, no analytics about you), this page governs garden. Payment is
handled by the payment service named when you subscribe, under its own policy.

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
