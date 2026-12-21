"""garden.toml: a garden's settings that are not plan data (where it is, its climate, what you grow in).

Read with the standard tomllib (Python 3.11+) or tomli on 3.9/3.10 (same API; pyproject installs it there).
Written by a small writer for the flat shape garden uses: [table] key = string | number | bool | [scalars].

KEYS lists every setting garden understands, with its type and default; `garden config set` validates against it."""
import datetime as dt
import os, re

try:
    import tomllib
except ImportError:            # Python 3.9 / 3.10
    import tomli as tomllib    # noqa: F401

from .db import GardenError

FORMAT = 1                     # [garden] format: version of this file's layout


def _mmdd(v):
    v = str(v).strip()
    if not re.match(r"^\d\d-\d\d$", v):
        raise ValueError("use MM-DD, e.g. 03-20")
    dt.date(2001, int(v[:2]), int(v[3:]))          # rejects 02-30; 2001 is not a leap year, so 02-29 is refused too
    return v


def _choice(*opts):
    def f(v):
        v = str(v).strip().lower()
        if v not in opts:
            raise ValueError("one of: " + ", ".join(opts))
        return v
    f.choices = opts
    return f


def _bool(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("y", "yes", "true", "1", "on"):
        return True
    if s in ("n", "no", "false", "0", "off"):
        return False
    raise ValueError("yes or no")


def _ints(v):
    if isinstance(v, list):
        return [int(x) for x in v]
    return [int(x) for x in re.split(r"[,\s]+", str(v).strip()) if x]


def _weeks(v):
    """Whole weeks, 0 to 26: "6" -> 6."""
    weeks = int(str(v).strip())
    if not 0 <= weeks <= 26:
        raise ValueError("0 to 26 weeks")
    return weeks


def _pounds(v):
    """Pounds, 0 or more: "15" -> 15.0."""
    pounds = float(v)
    if pounds < 0:
        raise ValueError("0 or more pounds")
    return pounds


def _owned(v):
    """Bags owned per size: "5:12, 7:4" (12 five-gallon bags, 4 seven-gallon) -> ["5:12", "7:4"]."""
    items = v if isinstance(v, list) else [part for part in re.split(r"[,\s]+", str(v).strip()) if part]
    owned = []
    for item in items:
        gallons, separator, count = str(item).partition(":")
        if not separator:
            raise ValueError("size:count pairs, e.g. 5:12, 7:4")
        owned.append("%g:%d" % (float(gallons), int(count)))
    return owned


def need_lb_per_week(settings):
    """The household's weekly need in pounds (growing.need_lb_per_week), or None when not set (0)."""
    return get(settings, "growing.need_lb_per_week") or None


def bags_owned(settings):
    """{gallons: count} from growing.bags_owned (empty when you have not counted them)."""
    return {float(item.split(":")[0]): int(item.split(":")[1]) for item in get(settings, "growing.bags_owned") or []}


def _count(v):
    """A whole number, 1 or more: "5" -> 5."""
    number = int(str(v).strip())
    if number < 1:
        raise ValueError("1 or more")
    return number


def _year(v):
    y = int(v)
    if not 2000 <= y <= 2099:
        raise ValueError("a year between 2000 and 2099")
    return y


def _lat(v):
    x = float(v)
    if not -66.5 <= x <= 66.5:
        raise ValueError("a latitude between -66.5 and 66.5")
    return x


def _text(v):
    return str(v).strip()


def _prob(v):
    x = int(str(v).strip().rstrip("%").strip())
    if x not in (10, 30, 50):
        raise ValueError("10, 30 or 50")
    return x
_prob.choices = ("10", "30", "50")


# dotted key -> (type converter, default, help)
KEYS = {
    "garden.name":           (_text, "", "the garden's name, as you write it (its folder's name is this made URL-safe)"),
    "plan.year":             (_year, None, "the season you are planning (spring frost of this year)"),
    "site.postal_code":      (_text, "", "postal code; `garden config zone` looks up zone, latitude, frost dates (US)"),
    "site.country":          (_text, "US", "country code"),
    "site.zone":             (_text, "6b", "hardiness zone (default: the example site, Lawrence, KS, 66044; #169)"),
    "site.latitude":         (_lat, 39.0, "latitude, for day length (winter slowdown)"),
    "site.last_spring_frost": (_mmdd, "04-17", "average last spring frost, MM-DD"),
    "site.first_fall_frost": (_mmdd, "10-22", "average first fall frost, MM-DD"),
    "site.frost_probability": (_prob, 30, "frost dates at 50 (median date), 30 (the Almanac's; default) or 10 % "
                                          "(most cautious); change: garden config set site.frost_probability 10, "
                                          "then garden config zone"),
    "site.source":           (_text, "", "where zone, latitude and frost dates came from (written by the lookup)"),
    "growing.medium":        (_choice("containers", "ground", "both"), "containers", "where you grow"),
    "growing.bag_sizes":     (_ints, [5, 7, 10], "grow-bag sizes you own, gallons"),
    "growing.bags_owned":    (_owned, [], "how many bags of each size you own, e.g. 5:12, 7:4 (garden shop)"),
    "growing.need_lb_per_week": (_pounds, 0.0, "food your household needs each week, lb: any week below it is a "
                                               "lean, hunger-gap week (garden plant gaps); 0 = not feeding anyone"),
    "growing.perennials":    (_bool, True, "include perennials"),
    "growing.winter":        (_bool, False, "keep gardening through the cold months: garden cal adds a weekly "
                                            "soil-temperature reminder through them (docs/ag_science/soil_temp.md, #180)"),
    "growing.start_from":    (_choice("seed", "starts", "both"), "both", "start from seed, bought starts, or both"),
    "units.system":          (_choice("imperial", "metric"), "imperial", "units"),
    "units.currency":        (_text, "USD", "currency"),
    "market.region":         (_text, "Atlanta, GA", "market region for farmers-market prices"),
    "calendar.events":       (_choice("weekly", "each"), "weekly", "garden cal: one event per week with tasks (weekly), "
                                                               "or one per task (each)"),
    "calendar.soil_temperature": (_bool, True, "garden cal: the weekly soil-temperature reminder through the cold "
                                               "months, when it applies (no turns it off; #180)"),
    "calendar.soil_temperature_margin_weeks": (_weeks, 6, "garden cal: the soil-temperature reminder starts this many weeks "
                                                          "before the first fall frost and runs this many after the "
                                                          "last spring frost, while the soil cools and warms (#189)"),
    "upgrade.check_frequency": (_choice("manually", "never", "daily", "weekly", "monthly"), "daily",
                                "how often garden doctor checks for a newer version (#151); garden upgrade check "
                                "always checks"),
    "upgrade.channel":       (_choice("stable", "rc", "beta", "alpha", "all"), "stable",
                              "which versions count as newer: releases only (stable), or also release candidates, "
                              "betas, alphas, or every version tag (all)"),
    "upgrade.backup_dir":    (_text, "~/.backups/garden", "where garden upgrade keeps its backups, in YYYY/MM folders, "
                                                       "outside the garden so they survive it (#151 Q4)"),
    "history.snapshot":      (_choice("on-close", "periodic"), "on-close",
                              "when garden keeps a snapshot of your plan (#295): on-close = when garden closes after a "
                              "change (each command, or the window) and when you ask (garden history save); periodic = "
                              "also after history.changes changes or history.minutes minutes, whichever comes first"),
    "history.changes":       (_count, 5, "periodic snapshots: take one after this many changes"),
    "history.minutes":       (_count, 10, "periodic snapshots: or after this many minutes since the first change "
                                          "not yet in a snapshot"),
    "ads.feed":              (_text, "", "a card feed (JSON) the app's card space shows, relative to this file or "
                                         "absolute; empty (the default) means no card space at all (#444)"),
    "ads.off":               (_bool, False, "hide the card space even when a feed is set (#444)"),
    "paths.data":            (_text, "data", "the data folder, relative to this file or absolute"),
    "paths.code":            (_text, "", "the garden program that made this garden (for information)"),
}


def convert(key, value):
    if key not in KEYS:
        raise GardenError("unknown setting %r; see `garden config show --all`" % key)
    try:
        return KEYS[key][0](value)
    except (ValueError, TypeError) as e:
        raise GardenError("%s: %r is not valid (%s)" % (key, value, e))


def read(path):
    with open(path, "rb") as f:
        try:
            return tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ValueError("%s: %s" % (path, e))


# ------------------------------------------------------------------ writer
def _q(s):
    out = ['"']
    for ch in s:
        if ch in '"\\':
            out.append("\\" + ch)
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\u%04X" % ord(ch))
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _key(k):
    return k if re.match(r"^[A-Za-z0-9_-]+$", k) else _q(k)


def _val(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_val(x) for x in v) + "]"
    if isinstance(v, (dt.date, dt.datetime)):
        return _q(v.isoformat())
    return _q(str(v))


def dumps(data, comments=None):
    """TOML text for {table: {key: scalar or list}} (plus top-level scalars). comments: {table: text}."""
    comments = comments or {}
    lines = []
    for k, v in data.items():
        if not isinstance(v, dict):
            lines.append("%s = %s" % (_key(k), _val(v)))
    for t, body in data.items():
        if not isinstance(body, dict):
            continue
        if lines:
            lines.append("")
        if t in comments:
            lines += ["# " + c for c in comments[t].splitlines()]
        lines.append("[%s]" % _key(t))
        for k, v in body.items():
            if v is None:
                continue
            if isinstance(v, dict):
                raise ValueError("nested table %s.%s is not supported" % (t, k))
            lines.append("%s = %s" % (_key(k), _val(v)))
    return "\n".join(lines) + "\n"


def write(path, data, comments=None):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(dumps(data, comments))
    os.replace(tmp, path)


# ------------------------------------------------------------------ a garden's settings
def get(data, key, default=None):
    t, _, k = key.partition(".")
    return data.get(t, {}).get(k, default)


def set_(data, key, value):
    t, _, k = key.partition(".")
    data.setdefault(t, {})[k] = value
    return data


def defaults():
    out = {}
    for key, (_, d, _) in KEYS.items():
        if d is not None:
            set_(out, key, d)
    return out


def locate(data_dir_arg=None):
    """(path of the garden.toml in use, its contents) for `garden config`; GardenError when there is none."""
    from . import paths
    data, ws, how = paths.resolve(data_dir_arg)
    if not ws:
        raise GardenError("No garden.toml for the data folder %s (chosen by: %s). `garden init` creates one; "
                          "`garden config paths` shows where garden looks." % (data, how))
    p = os.path.join(ws, paths.CONFIG_NAME)
    try:
        return p, read(p)
    except ValueError as e:
        raise GardenError(str(e))
