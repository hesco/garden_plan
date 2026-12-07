"""Move the plan when the site's frost dates change, and say which plantings move (#40).

Planting dates hang on anchors: LSF27 is the last spring frost of 2027, FFF27 the first fall frost. garden.toml keeps
the frost dates as month and day (site.last_spring_frost = "03-20"); the plan's Settings keeps the dated anchors
(LSF27 = 2027-03-20, LSF28 = 2028-03-20). Changing a frost date moves every anchor of that kind, and with it every
planting counted from those anchors.

    report = preview(connection, {"site.last_spring_frost": "04-01"})     # what would change: nothing is written
    apply(connection, data_folder, config_path, config_data, report)    # write it

Plantings already in the ground (with a planted_date_actual) keep their dates; they are reported, not moved.
Plan year and latitude do not move dates here: a new plan year is a new garden (`garden init --year`), and latitude
only annotates the winter-stall estimates.
"""
import dataclasses
import os
import re

from . import config, model, textio, workspace
from .model import inputs as plan_inputs
from .model.numbers import is_blank, number_or_zero

ANCHOR_KIND_BY_SETTING = {"site.last_spring_frost": "LSF", "site.first_fall_frost": "FFF"}
ANCHOR_NAME = re.compile(r"^(LSF|FFF)(\d\d)$")
ACTION_WORD = {"start indoors": "start", "transplant": "transplant", "direct sow": "sow"}
DATES_COMPARED = ["action_date", "in_bag_date", "first_harvest_date", "harvest_window_end"]


@dataclasses.dataclass
class AnchorChange:
    name: str               # LSF27
    old_date: object        # datetime.date
    new_date: object

    @property
    def days(self):
        return (self.new_date - self.old_date).days


@dataclasses.dataclass
class PlantingMove:
    planting_id: str
    row_type: str
    planting_number: int
    species_variety: str
    action: str             # start, transplant, sow, plant
    old_date: object        # action date before
    new_date: object        # action date after


@dataclasses.dataclass
class SiteChangeReport:
    setting_changes: dict           # {key: (old value, new value)}
    anchor_changes: list            # [AnchorChange]
    moved: list                     # [PlantingMove] enabled plantings (bags above 0) whose dates move
    disabled_moved: int             # plantings with 0 bags on the moved anchors: they follow, unlisted
    already_planted: int            # plantings on the moved anchors kept by their planted_date_actual
    on_other_anchors: int           # plantings counted from anchors that do not change
    notes: list                     # sentences for the gardener

    @property
    def moves_anything(self):
        return bool(self.anchor_changes)


def preview(connection, config_data, new_values):
    """What changing these settings would do to the plan. new_values: {dotted key: validated value}.
    config_data: garden.toml as read (config.read), for the current values."""
    setting_changes = {}
    for key, new_value in new_values.items():
        old_value = config.get(config_data, key)
        if old_value != new_value:
            setting_changes[key] = (old_value, new_value)

    inputs = plan_inputs.read_inputs(connection)
    anchor_changes = changed_anchors(inputs.settings.anchor_dates, setting_changes)
    notes = notes_for(setting_changes, anchor_changes)
    if not anchor_changes:
        return SiteChangeReport(setting_changes, [], [], 0, 0, len(inputs.plantings), notes)

    before = model.calculate_from_inputs(inputs).plantings
    for change in anchor_changes:
        inputs.settings.anchor_dates[change.name] = change.new_date
    after = model.calculate_from_inputs(inputs).plantings

    moved_anchors = {change.name for change in anchor_changes}
    moved, disabled_moved, already_planted, on_other_anchors = [], 0, 0, 0
    for planting, old, new in zip(inputs.plantings, before, after):
        if planting["anchor"] not in moved_anchors:
            on_other_anchors += 1
        elif not is_blank(planting["planted_date_actual"]):
            already_planted += 1
        elif all(old[column] == new[column] for column in DATES_COMPARED):
            on_other_anchors += 1
        elif number_or_zero(planting["bags_to_plant"]) <= 0:
            disabled_moved += 1
        else:
            moved.append(PlantingMove(planting["planting_id"], planting["row_type"], planting["planting_number"],
                                      planting["species_variety"], action_word(planting["row_type"]),
                                      old["action_date"], new["action_date"]))
    return SiteChangeReport(setting_changes, anchor_changes, moved, disabled_moved, already_planted,
                            on_other_anchors, notes)


def changed_anchors(anchor_dates, setting_changes):
    """[AnchorChange] for every LSF/FFF anchor whose date the new frost settings move."""
    changes = []
    for name, old_date in anchor_dates.items():
        match = ANCHOR_NAME.match(name)
        if not match:
            continue
        kind, two_digit_year = match.groups()
        for key, (_, new_month_day) in setting_changes.items():
            if ANCHOR_KIND_BY_SETTING.get(key) != kind:
                continue
            new_date = workspace.mmdd_date(2000 + int(two_digit_year), new_month_day)
            if new_date != old_date:
                changes.append(AnchorChange(name, old_date, new_date))
    return sorted(changes, key=lambda change: change.old_date)


def notes_for(setting_changes, anchor_changes):
    notes = []
    if "site.zone" in setting_changes and not anchor_changes:
        notes.append("A zone change alone: no planting dates move. Frost dates are separate settings; "
                     "`garden config zone` looks them up from your postal code.")
    if "site.latitude" in setting_changes:
        notes.append("Latitude does not move planting dates; the winter-stall dates on Settings stay as they are.")
    if "plan.year" in setting_changes:
        notes.append("The plan year is recorded, but an existing plan does not move to another year: "
                     "start a new garden for it with `garden init --year`.")
    return notes


def action_word(row_type):
    if row_type in ACTION_WORD:
        return ACTION_WORD[row_type]
    return "plant" if str(row_type).startswith("plant") else str(row_type)


def apply(connection, data_folder, config_path, config_data, report):
    """Write the change: the anchors in Settings, then garden.toml, then the text dump and the calculated results."""
    with connection:
        for change in report.anchor_changes:
            connection.execute("UPDATE settings SET b = ? WHERE a = ?", (change.new_date.isoformat(), change.name))

    for key, (_, new_value) in report.setting_changes.items():
        config.set_(config_data, key, new_value)
    config.write(config_path, config_data)

    stale_paths = textio.stale_files(connection, data_folder)
    texts = textio.render_all(connection)
    for relative_path in stale_paths:
        textio.write_if_changed(os.path.join(data_folder, relative_path), texts[relative_path])

    model.update(connection, data_folder)
    return stale_paths


def describe(report):
    """The report as lines of text, for the command line."""
    lines = []
    for key, (old_value, new_value) in report.setting_changes.items():
        old_text = config._val(old_value) if old_value is not None else "(not set)"
        lines.append("%s: %s -> %s" % (key, old_text, config._val(new_value)))

    if report.anchor_changes:
        lines.append("Anchors:")
        for change in report.anchor_changes:
            lines.append("  %-5s  %s -> %s  (%+d days)" % (change.name, change.old_date, change.new_date, change.days))

        lines.append("Plantings that move (%d):" % len(report.moved))
        for move in report.moved:
            lines.append("  %-30s %-14s #%-3s %s %s -> %s" % (move.planting_id, move.row_type, move.planting_number,
                                                             move.action, move.old_date, move.new_date))

        kept = ["%d already planted" % report.already_planted,
                "%d on other anchors" % report.on_other_anchors]
        if report.disabled_moved:
            kept.append("%d with 0 bags follow the anchors" % report.disabled_moved)
        lines.append("Not moved: " + "; ".join(kept) + ".")

    lines.extend(report.notes)
    return lines
