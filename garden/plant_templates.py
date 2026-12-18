"""`garden plant templates [CROP]`: planting templates, per crop, judged against your garden.toml answers (#47).

Crops left out by your answers (perennials = no) are hidden; --all shows them with the reason. A window marked *
suits how you start plants (start_from); ! lines are things to watch, such as a crop that needs a bigger bag than
any you own."""
from . import codes, db, paths
from .cli import OK

TARGET, NAME, HELP = 'plant', 'templates', 'planting templates, per crop'


def add_arguments(p):
    p.add_argument("crop", metavar="CROP", nargs="?")
    p.add_argument("--all", action="store_true", help="also list the crops your garden.toml answers leave out")


def run(a, out):
    from . import plant
    root = db.data_dir(a.data_dir)
    connection = db.connect(root, readonly=a.dry_run)
    if not a.dry_run:
        codes.ensure(connection)                 # so every crop shows a code (#229), yours included
    preferences = plant.growing_preferences(root)
    delta = plant.year_delta(connection)
    choices = plant.template_choices(connection, preferences, delta)

    if not a.crop:
        print_crop_list(out, choices, a.all, codes.codes_by_name(connection, "variety"))
        return OK

    crop = a.crop = codes.resolve_argument(connection, "variety", a.crop, out)
    if not any(choice["crop"] == crop for choice in choices) or plant.only_variety_windows(connection, crop):
        crop, how = plant.resolve(connection, a.crop, paths.crop_reference(root))
        out.info("%s: using the %s." % (a.crop, how))

        if how == plant.ESTIMATED_HOW:
            print_estimated_windows(out, plant, plant.windows(connection, crop, delta))
            return OK
    yours = plant.gardeners_window_ids(connection)
    for choice in choices:
        if choice["crop"] == crop:
            print_window(out, plant, choice, delta, yours)

    if a.crop != crop:
        print_variety_windows(out, plant, plant.windows_for_variety(connection, a.crop, crop, delta), crop, yours)
    return OK


def print_variety_windows(out, plant, windows, crop, yours):
    """The windows the gardener added for this variety alone (#293), beside its crop's."""
    for key, rows in windows.items():
        if rows and rows[0]["crop"] != crop:
            out.info("  %s   (yours, this variety only)" % plant.window_label(key, rows))
            for row in rows:
                out.info("    #%d %-14s %-38s offset %+d" % (row["planting_number"], row["row_type"],
                                                            row["planting_id"], row["offset_days"]))


def print_crop_list(out, choices, show_all, variety_codes=None):
    """One line per crop: its short code (#229), name, rows and windows."""
    variety_codes = variety_codes or {}
    by_crop = {}
    for choice in choices:
        by_crop.setdefault(choice["crop"], []).append(choice)
    hidden = 0
    for crop, crop_choices in by_crop.items():
        included = any(choice["included"] for choice in crop_choices)
        if not included and not show_all:
            hidden += 1
            continue
        row_count = sum(len(choice["rows"]) for choice in crop_choices)
        windows = ", ".join("%s%s/%s" % ("*" if choice["preferred"] else "", choice["window"][0], choice["window"][1])
                            for choice in crop_choices)
        out.info("%-6s %-48s %3d row(s): %s" % (variety_codes.get(crop, ""), crop, row_count, windows))
        if not included:
            out.info("    left out: %s" % "; ".join(crop_choices[0]["reasons"]))
        for warning in sorted({warning for choice in crop_choices for warning in choice["warnings"]}):
            out.detail("    ! " + warning)
    if hidden:
        out.info("(%d crop(s) left out by your garden.toml answers; --all lists them)" % hidden)


def print_estimated_windows(out, plant, windows):
    """Windows estimated from a crop's values (#292): the window, then the note saying how it was worked out."""
    for key, rows in windows.items():
        out.info("  %s   ESTIMATED" % plant.window_label(key, rows))
        out.info("      %s" % rows[0]["notes"])


def print_window(out, plant, choice, delta, yours=()):
    successions, interval = plant.defaults(choice["rows"])
    mark = "*" if choice["preferred"] else " "
    owner = "   (yours)" if any(row["planting_id"] in yours for row in choice["rows"]) else ""
    out.info("%s %s   (default successions %d, interval %s)%s" % (mark, plant.window_label(choice["window"], choice["rows"]),
                                                                  successions, interval, owner))
    for reason in choice["reasons"]:
        out.info("    left out: " + reason)
    for warning in choice["warnings"]:
        out.info("    ! " + warning)
    for row in choice["rows"]:
        anchors = "|".join(plant.shift_anchor(part, delta) for part in row["planting_id"].split("|"))
        out.info("    #%s %-14s %-38s offset %+d" % (row["planting_number"], row["row_type"], anchors,
                                                      row["offset_days"] or 0))
