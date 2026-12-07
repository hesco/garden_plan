"""`garden config show`: this garden's settings from garden.toml, one `key = value` per line.
--all also lists the settings garden knows that the file leaves at their defaults."""
from . import config
from .cli import OK

TARGET, NAME, HELP = "config", "show", "show this garden's settings (garden.toml)"


def add_arguments(p):
    p.add_argument("--all", action="store_true", help="also settings left at their defaults, with help")


def settings(data, all_keys=False):
    """[(key, value, is_default, help)] for the known keys, plus any unknown keys in the file."""
    out = []
    for key, (_, default, help_) in config.KEYS.items():
        v = config.get(data, key)
        if v is not None:
            out.append((key, v, False, help_))
        elif all_keys:
            out.append((key, default, True, help_))
    for t, body in data.items():
        if isinstance(body, dict):
            for k, v in body.items():
                if "%s.%s" % (t, k) not in config.KEYS and t != "garden":
                    out.append(("%s.%s" % (t, k), v, False, "(not a setting garden knows)"))
    return out


def run(a, out):
    path, data = config.locate(a.data_dir)
    out.info("# %s" % path)
    for key, v, is_default, help_ in settings(data, a.all):
        line = "%s = %s" % (key, config._val(v) if v is not None else "(none)")
        if a.all:
            line = "%-40s # %s%s" % (line, "default; " if is_default else "", help_)
        print(line)
    return OK
