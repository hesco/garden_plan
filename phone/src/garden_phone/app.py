"""The phone app's window (#359): record an entry, see the latest, export the log. The work is in notebook.py."""
import datetime
import os

import toga
from toga.style.pack import COLUMN, ROW, Pack

from garden_phone import notebook

MARGIN = 8

# Android's drop-down menus drew their open lists in type too small to read on a Galaxy S21 FE, whatever font size they
# were given (@hesco, 2026-12-19, screenshots on #362). So choices open a page of ordinary buttons instead.
CHOICE_HEIGHT = 56


class GardenNotebook(toga.App):
    """A garden notebook on the phone, with no network: garden's own Python keeps the log."""

    def startup(self):
        self.data = notebook.ensure_garden(self.paths.data)

        self.kind = notebook.entry_types_in(notebook.EVERYDAY)[0]
        self.kind_button = toga.Button(self.kind, on_press=self.choose_kind, style=Pack(flex=1))
        self.happened_on = toga.DateInput(value=datetime.date.today(), style=Pack(flex=1))
        self.crop = toga.TextInput(placeholder="crop or variety (optional)", style=Pack(flex=1))
        self.quantity = toga.NumberInput(step=0.1, min=0, style=Pack(flex=1))
        self.unit = notebook.UNITS[0]
        self.unit_button = toga.Button(self.unit, on_press=self.choose_unit, style=Pack(width=110))
        self.note = toga.MultilineTextInput(placeholder="note (optional)", style=Pack(height=80))
        self.status = toga.Label("", style=Pack(margin_top=MARGIN))
        self.latest = toga.MultilineTextInput(readonly=True, style=Pack(flex=1))

        self.form = toga.Box(
            children=[
                labelled("Kind", self.kind_button),
                labelled("Date", self.happened_on),
                labelled("Crop", self.crop),
                toga.Box(children=[self.quantity, self.unit_button], style=Pack(direction=ROW, margin_bottom=MARGIN)),
                self.note,
                toga.Box(
                    children=[
                        toga.Button("Save", on_press=self.save, style=Pack(flex=1, margin_right=MARGIN)),
                        toga.Button("Export the log", on_press=self.export, style=Pack(flex=1)),
                    ],
                    style=Pack(direction=ROW, margin_top=MARGIN),
                ),
                self.status,
                toga.Label("Latest entries", style=Pack(margin_top=MARGIN, font_weight="bold")),
                self.latest,
            ],
            style=Pack(direction=COLUMN, margin=MARGIN, flex=1),
        )

        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = self.form
        self.main_window.show()
        self.show_latest()

    def choose_kind(self, widget):
        """A page of buttons, grouped as `garden log types` groups them (Everyday first): tap one to choose it."""
        sections = [(title, notebook.entry_types_in(title)) for title in notebook.entry_groups()]
        self.show_choices("Kind of entry", sections, self.pick_kind)

    def pick_kind(self, name):
        self.kind = name
        self.kind_button.text = name
        self.main_window.content = self.form

    def choose_unit(self, widget):
        self.show_choices("Unit", [("", list(notebook.UNITS))], self.pick_unit)

    def pick_unit(self, name):
        self.unit = name
        self.unit_button.text = name
        self.main_window.content = self.form

    def show_choices(self, title, sections, pick):
        """Replace the form with a scrolling page: a heading per section, a full-width button per choice, and Back."""
        rows = [toga.Label(title, style=Pack(font_weight="bold", margin_bottom=MARGIN))]
        for heading, names in sections:
            if heading:
                rows.append(toga.Label(heading, style=Pack(font_weight="bold", margin_top=MARGIN)))
            for name in names:
                rows.append(toga.Button(name, on_press=lambda widget, name=name: pick(name),
                                        style=Pack(height=CHOICE_HEIGHT, margin_top=4)))
        rows.append(toga.Button("Back", on_press=lambda widget: self.back_to_form(),
                                style=Pack(height=CHOICE_HEIGHT, margin_top=MARGIN)))

        page = toga.Box(children=rows, style=Pack(direction=COLUMN, margin=MARGIN))
        self.main_window.content = toga.ScrollContainer(content=page, horizontal=False)

    def back_to_form(self):
        self.main_window.content = self.form

    def save(self, widget):
        """Record the entry; say what it lacks, if anything, and clear the form for the next one."""
        quantity = self.quantity.value
        entry = notebook.record(
            self.data,
            self.kind,
            happened_on=self.happened_on.value.isoformat() if self.happened_on.value else None,
            crop=self.crop.value.strip(),
            quantity=None if quantity is None else str(quantity),
            unit=self.unit,
            note=self.note.value.strip(),
        )

        warnings = "; ".join(entry.get("warnings") or [])
        self.status.text = "Saved: %s%s" % (notebook.entry_line(entry), " (%s)" % warnings if warnings else "")
        self.crop.value = ""
        self.quantity.value = None
        self.note.value = ""
        self.show_latest()

    def export(self, widget):
        """Write the log as a file for `garden log import` on the computer, and say where it is."""
        folder = outbox_folder(self.paths.data)
        path = notebook.export(self.data, folder)
        self.status.text = "Exported to %s" % path

    def show_latest(self):
        self.latest.value = "\n".join(notebook.recent(self.data)) or "No entries yet."


def labelled(label, widget):
    """A row: a fixed-width label, then the widget."""
    return toga.Box(
        children=[toga.Label(label, style=Pack(width=60)), widget],
        style=Pack(direction=ROW, margin_bottom=MARGIN),
    )


def outbox_folder(app_data):
    """Where an exported log goes: on Android, Documents/garden/outbox, which a USB cable reaches; elsewhere, or if
    Android won't allow it, the app's own folder."""
    try:
        from java import jclass

        environment = jclass("android.os.Environment")
        documents = environment.getExternalStoragePublicDirectory(environment.DIRECTORY_DOCUMENTS).getAbsolutePath()
        folder = os.path.join(str(documents), "garden", "outbox")
        os.makedirs(folder, exist_ok=True)
        return folder
    except Exception:
        return os.path.join(str(app_data), "outbox")


def main():
    return GardenNotebook()
