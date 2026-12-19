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

# The form scrolls, so the phone's keyboard never hides its lower half for good (@hesco, 2026-12-19: "my keyboard pops
# up and leaves me no means for losing it so I can see the bottom of the form"); the latest entries get a fixed height
# inside it.
LATEST_HEIGHT = 240


class GardenNotebook(toga.App):
    """A garden notebook on the phone, with no network: garden's own Python keeps the log."""

    def startup(self):
        self.data = notebook.ensure_garden(self.paths.data)

        self.kind = notebook.entry_types_in(notebook.EVERYDAY)[0]
        self.kind_button = toga.Button(self.kind, on_press=self.choose_kind, style=Pack(flex=1))
        self.happened_on = toga.DateInput(value=datetime.date.today(), style=Pack(flex=1))
        self.crop = toga.TextInput(placeholder="crop or variety (optional)", on_change=self.offer_varieties,
                                   on_confirm=lambda widget: self.quantity.focus(), style=Pack(flex=1))
        self.crop_suggestions = toga.Box(style=Pack(direction=COLUMN))
        self.quantity = toga.NumberInput(step=0.1, min=0, style=Pack(flex=1))
        self.unit = notebook.UNITS[0]
        self.unit_button = toga.Button(self.unit, on_press=self.choose_unit, style=Pack(width=110))
        self.note = toga.MultilineTextInput(placeholder="note (optional)", style=Pack(height=80))
        self.status = toga.Label("", style=Pack(margin_top=MARGIN))
        self.latest = toga.MultilineTextInput(readonly=True, style=Pack(height=LATEST_HEIGHT))

        self.form = toga.Box(
            children=[
                labelled("Kind", self.kind_button),
                labelled("Date", self.happened_on),
                labelled("Crop", self.crop),
                self.crop_suggestions,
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
            style=Pack(direction=COLUMN, margin=MARGIN),
        )
        self.form_page = toga.ScrollContainer(content=self.form, horizontal=False)

        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = self.form_page
        self.main_window.show()
        self.show_latest()

    def choose_kind(self, widget):
        """First the groups (Everyday, The life of a planting, Care …); a group's page then lists its kinds. One choice
        at a time (@hesco, 2026-12-19: "a choice at one level populated the specific choices at the next level")."""
        groups = notebook.entry_groups()
        self.show_choices("Kind of entry: which group?", [("", groups)], self.choose_kind_in)

    def choose_kind_in(self, group_title):
        self.show_choices(group_title, [("", notebook.entry_types_in(group_title))], self.pick_kind)

    def pick_kind(self, name):
        self.kind = name
        self.kind_button.text = name
        self.main_window.content = self.form_page

    def choose_unit(self, widget):
        self.show_choices("Unit", [("", list(notebook.UNITS))], self.pick_unit)

    def pick_unit(self, name):
        self.unit = name
        self.unit_button.text = name
        self.main_window.content = self.form_page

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
        self.main_window.content = self.form_page

    def offer_varieties(self, widget):
        """As the Crop field is typed in, offer the garden's varieties that match, as buttons under it (up to 8)."""
        for child in list(self.crop_suggestions.children):
            self.crop_suggestions.remove(child)

        typed = self.crop.value or ""
        if typed in self.chosen_varieties():
            return
        for name in notebook.find_varieties(self.data, typed):
            self.crop_suggestions.add(toga.Button(name, on_press=lambda widget, name=name: self.pick_variety(name),
                                                  style=Pack(margin_top=2)))

    def chosen_varieties(self):
        return getattr(self, "_chosen", set())

    def pick_variety(self, name):
        self._chosen = {name}
        self.crop.value = name
        for child in list(self.crop_suggestions.children):
            self.crop_suggestions.remove(child)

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
