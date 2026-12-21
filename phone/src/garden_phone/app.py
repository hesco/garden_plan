"""The phone app's window (#359): record an entry, see the latest, export the log. The work is in notebook.py."""
import datetime
import os
import textwrap
import webbrowser

import toga
from toga.style.pack import COLUMN, ROW, Pack

from garden_phone import discovery, notebook, pages, settings

MARGIN = 8

# White space around every page's content, and the logo's place at the top left (a placeholder until garden has its
# own: @hesco, 2026-12-19, "We need a logo in top left corner, at least a place holder for it, a small bit of padding").
PAGE_MARGIN = 16
RESOURCES = os.path.join(os.path.dirname(__file__), "resources")
LOGO = os.path.join(RESOURCES, "logo.png")

# garden's docs/ as HTML, put into the app by phone/tools/build_docs.py at each build (#391).
DOCS = os.path.join(RESOURCES, "docs")
DOCS_INDEX = "app/phone/INDEX.html"
DESKTOP_EXPLAINED_PAGE = "app/phone/desktop_explained.html"

# The footer's type and the space above it (#403).
FOOTER_SIZE = 11
FOOTER_SPACE = 48
LOGO_SIZE = 40

# Back's own colour: Okabe-Ito blue, readable with every colour-vision deficiency; its arrow and its place first are
# the other cues.
BACK_COLOUR = "#0072B2"

# Export the log, away from Save and unlike it (@hesco, 2026-12-19: "should not be immediately next to the Save ...
# a distinctively designed button"): Okabe-Ito orange. It lives on Sync now, which it is the hand-carried form of
# (@hesco, 2026-12-20: "Export the log is now subsumed by Sync Desktop with Phone").
EXPORT_COLOUR = "#E69F00"
RIGHT_TO_LEFT_LANGUAGES = {"ar", "he", "iw", "fa", "ur", "yi", "ps", "sd", "ug", "dv", "ckb"}

# Android's drop-down menus drew their open lists in type too small to read on a Galaxy S21 FE, whatever font size they
# were given (@hesco, 2026-12-19, screenshots on #362). So choices open a page of ordinary buttons instead.
CHOICE_HEIGHT = 56
YES, NO = "Yes", "No"

# Toga's Label never wraps: Android lays it out as wide as its text, and the page grows past the screen with no way to
# scroll to the rest (@hesco, 2026-12-20, on 0.90.0's pages). So text is wrapped to the screen before it's shown, at a
# letter width a little wider than Roboto's average, so a line never quite reaches the edge. Toga's font sizes are
# points, a third bigger than the screen's own units (dp); the average letter is about half its size.
LETTER_WIDTH_PER_POINT = 0.75
BODY_FONT_SIZE = 14
NARROWEST_SCREEN = 320

# The form scrolls, so the phone's keyboard never hides its lower half for good (@hesco, 2026-12-19: "my keyboard pops
# up and leaves me no means for losing it so I can see the bottom of the form"); the latest entries get a fixed height
# inside it.


class GardenNotebook(toga.App):
    """A garden notebook on the phone, with no network: garden's own Python keeps the log."""

    def startup(self):
        self.data = notebook.ensure_garden(self.paths.data)
        self.settings_folder = self.paths.data

        self.kind = notebook.entry_types_in(notebook.EVERYDAY)[0]
        self.kind_button = toga.Button(self.kind, on_press=self.choose_kind, style=Pack(flex=1))
        self.extras = toga.Box(style=Pack(direction=COLUMN))
        self.extra_fields = {}
        self.happened_on = toga.DateInput(value=datetime.date.today(), style=Pack(flex=1))
        self.crop = toga.TextInput(placeholder="crop or variety (optional)", on_change=self.offer_varieties,
                                   on_confirm=lambda widget: self.quantity.focus(), style=Pack(flex=1))
        self.crop_suggestions = toga.Box(style=Pack(direction=COLUMN))
        self.quantity = toga.NumberInput(step=0.1, min=0, style=Pack(flex=1))
        self.unit = notebook.UNITS[0]
        self.unit_button = toga.Button(self.unit, on_press=self.choose_unit, style=Pack(width=110))
        self.note = toga.MultilineTextInput(placeholder="note (optional)", style=Pack(height=80, flex=1))
        self.status = toga.Label("", style=Pack(margin_left=PAGE_MARGIN, margin_right=PAGE_MARGIN, margin_top=4))
        self.latest = toga.Box(style=Pack(direction=COLUMN))
        self.replacing = None

        self.save_button = toga.Button("Save", on_press=self.save, style=Pack(flex=1))
        self.history = []
        self.form = toga.Box(
            children=[
                header(),
                labelled("Kind", self.kind_button),
                self.extras,
                labelled("Date", self.happened_on),
                labelled("Crop", self.crop),
                self.crop_suggestions,
                labelled("Amount", toga.Box(children=[self.quantity, self.unit_button], style=Pack(direction=ROW, flex=1))),
                labelled("Note", self.note),
                toga.Box(children=[self.save_button], style=Pack(direction=ROW, margin_top=MARGIN)),
                toga.Label("Latest entries", style=Pack(margin_top=MARGIN, font_weight="bold")),
                self.latest,
                self.footer(),
            ],
            style=Pack(direction=COLUMN, margin=PAGE_MARGIN),
        )
        # The status (Saved, Exported …) stays above the scrolling form, so it shows wherever the form is scrolled
        # to: under Save, a save's own confirmation was often off screen (#388, found by the emulator's tests).
        self.form_scroll = toga.ScrollContainer(content=self.form, horizontal=False, style=Pack(flex=1))
        self.form_page = toga.Box(children=[self.status, self.form_scroll], style=Pack(direction=COLUMN))

        self.main_window = toga.MainWindow(title=self.formal_name)
        self.add_menu()
        self.main_window.content = self.form_page
        self.main_window.show()
        self.show_extra_fields()
        self.show_latest()

    def add_menu(self):
        """The three-dot menu, every entry in it from the start (#388): built ones open their page, the others a page
        that says what they will do. Toga's own About gives way to the app's."""
        if toga.Command.ABOUT in self.commands:
            del self.commands[toga.Command.ABOUT]

        for position, entry in enumerate(pages.MENU):
            self.commands.add(toga.Command(lambda command, entry=entry: self.open_menu_entry(entry), text=entry.title,
                                           group=toga.Group.COMMANDS, order=position))

    def open_menu_entry(self, entry):
        if entry.title == pages.LOG:
            self.back_to_form()
        elif entry.title == "About":
            self.open_page(entry.title, pages.ABOUT + ("Version " + str(self.version or "") + ".",))
        elif entry.title.startswith("garden-plan"):
            if not self.open_document(entry.title, DESKTOP_EXPLAINED_PAGE):
                self.open_page(entry.title, pages.DESKTOP_EXPLAINED)
        elif entry.title == "Documentation":
            if not self.open_document(entry.title, DOCS_INDEX):
                self.open_page(entry.title, (pages.DOCS_MISSING,))
        elif entry.title == "Sync desktop with phone":
            self.open_sync()
        elif entry.title == "Configuration":
            self.open_configuration()
        else:
            self.open_page(entry.title, pages.dust_page_lines(entry))

    def open_page(self, title, lines=(), rows=()):
        """A page over the current one: the header, Back, its title, its paragraphs and any rows. Back returns to the
        page it was opened from (#388)."""
        heading = toga.Label(self.fitted(title, font_size=18), style=Pack(font_weight="bold", font_size=18,
                                                                           margin_bottom=MARGIN))
        paragraphs = [toga.Label(self.fitted(line), style=Pack(margin_bottom=MARGIN)) for line in lines]
        page = toga.Box(children=[header(), self.back_button(), heading] + paragraphs + list(rows) + [self.footer()],
                        style=Pack(direction=COLUMN, margin=PAGE_MARGIN))

        self.history.append(self.main_window.content)
        self.main_window.content = toga.ScrollContainer(content=page, horizontal=False)
        self.follow_system_back()

    def fitted(self, text, font_size=BODY_FONT_SIZE):
        """The text with its lines broken to fit the screen, as Label won't (#388)."""
        return fit_to_width(text, self.screen_width(), font_size)

    def screen_width(self):
        """The screen's width in its own units (dp). Android's window reports physical pixels, nearly three times as
        many on a phone (the emulator's acceptance run caught it, 2026-12-20), so Android's own display metrics come
        first."""
        try:
            metrics = self._impl.native.getResources().getDisplayMetrics()
            return metrics.widthPixels / metrics.density
        except Exception:
            pass
        try:
            width = self.main_window.size[0]
        except (AttributeError, TypeError, IndexError, ValueError):
            width = 0
        return width or NARROWEST_SCREEN

    def show_status(self, text):
        """The line above the form that says what just happened, wrapped to the screen."""
        self.status.text = self.fitted(text)

    def open_sync(self):
        """Sync: find the desktop on the home network (#390), saying first which port it looks on, with the way to
        change it (@hesco, 2026-12-19: "It should announce that it is scanning port 8000, and include link to config
        for changing that")."""
        values = settings.load(self.settings_folder)
        port = values["sync_port"]
        self.sync_status = toga.Label(self.fitted(discovery.scanning_message(port, discovery.own_address())),
                                      style=Pack(margin_bottom=MARGIN))
        self.sync_found = toga.Box(style=Pack(direction=COLUMN))
        chosen = toga.Label(self.fitted("Desktop: " + (values["desktop"] or "none chosen yet")),
                            style=Pack(margin_bottom=MARGIN))
        self.sync_chosen = chosen

        rows = [
            self.sync_status,
            toga.Button("Change the port: Configuration", on_press=lambda widget: self.open_configuration(),
                        style=Pack(height=CHOICE_HEIGHT, margin_bottom=MARGIN)),
            self.sync_found,
            chosen,
            toga.Button("Look again", on_press=lambda widget: self.start_looking(),
                        style=Pack(height=CHOICE_HEIGHT, margin_top=MARGIN)),
            toga.Label(self.fitted(pages.SYNC_BY_HAND), style=Pack(margin_top=PAGE_MARGIN)),
            toga.Button("⇪  Export the log", on_press=self.export,
                        style=Pack(height=CHOICE_HEIGHT, margin_top=MARGIN, font_weight="bold",
                                   background_color=EXPORT_COLOUR, color="#000000")),
        ]
        self.open_page("Sync desktop with phone", (pages.SYNC_COMING,), rows=rows)
        self.start_looking()

    def start_looking(self):
        """Ask the network in the background, so the page stays usable; the answers fill it in when they come."""
        port = settings.load(self.settings_folder)["sync_port"]
        self.sync_status.text = self.fitted(discovery.scanning_message(port, discovery.own_address()))
        try:
            future = self.loop.run_in_executor(None, discovery.look_for_gardens, port)
        except Exception:
            return
        future.add_done_callback(lambda done: self.loop.call_soon_threadsafe(self.show_found, port, done.result()))

    def show_found(self, port, found):
        """One garden: use it. Several: a button each, to choose. None: say so, and how to start one."""
        for child in list(self.sync_found.children):
            self.sync_found.remove(child)

        if not found:
            self.sync_status.text = self.fitted("No garden answered on port %d. %s" % (port, pages.SYNC_HOW))
        elif len(found) == 1:
            self.sync_status.text = self.fitted("Found %s." % found[0].describe())
            self.choose_desktop(found[0])
        else:
            self.sync_status.text = self.fitted("Found %d gardens on port %d: which is yours?" % (len(found), port))
            for garden in found:
                self.sync_found.add(toga.Button(garden.describe(),
                                                on_press=lambda widget, garden=garden: self.choose_desktop(garden),
                                                style=Pack(height=CHOICE_HEIGHT, margin_top=4)))

    def choose_desktop(self, garden):
        settings.save(self.settings_folder, desktop=garden.url)
        self.sync_chosen.text = self.fitted("Desktop: %s" % garden.describe())

    def open_configuration(self):
        """Configuration: the sync port and the desktop's address, typed by hand when finding it doesn't work."""
        values = settings.load(self.settings_folder)
        self.port_field = toga.NumberInput(value=values["sync_port"], min=1, max=65535, step=1, style=Pack(flex=1))
        self.desktop_field = toga.TextInput(value=values["desktop"], placeholder="http://192.168.1.20:8000",
                                            style=Pack(flex=1))
        self.configuration_status = toga.Label("", style=Pack(margin_top=MARGIN))
        rows = [
            labelled("Port", self.port_field),
            labelled("Desktop", self.desktop_field),
            toga.Button("Save the settings", on_press=lambda widget: self.save_configuration(),
                        style=Pack(height=CHOICE_HEIGHT, margin_top=MARGIN)),
            self.configuration_status,
        ]
        self.open_page("Configuration", ("The port garden's server listens on, on your desktop (8000 unless you "
                                         "changed it there).", pages.SETTINGS_COMING), rows=rows)

    def save_configuration(self):
        port = settings.valid_port(self.port_field.value)
        if port is None:
            kept = settings.load(self.settings_folder)["sync_port"]
            self.configuration_status.text = self.fitted("A port is a number from 1 to 65535; kept %d." % kept)
            return
        settings.save(self.settings_folder, sync_port=port, desktop=(self.desktop_field.value or "").strip())
        self.configuration_status.text = self.fitted("Saved: port %d." % port)

    def footer(self):
        """The three lines at the foot of every page, and any a build added (#403); white space above them keeps the
        page's last button clear of the screen's edge."""
        lines = []
        for text, url in pages.FOOTER:
            if "%s" in text:
                text = text % (self.version or "")
            if url:
                lines.append(toga.Button(text, on_press=lambda widget, url=url: webbrowser.open(url),
                                         style=Pack(font_size=FOOTER_SIZE, margin_top=2)))
            else:
                lines.append(toga.Label(self.fitted(text, FOOTER_SIZE), style=Pack(font_size=FOOTER_SIZE, margin_top=2)))

        for text in pages.footer_extra_lines(RESOURCES):
            lines.append(toga.Label(self.fitted(text, FOOTER_SIZE),
                                    style=Pack(font_size=FOOTER_SIZE, margin_top=2, font_weight="bold")))
        return toga.Box(children=lines, style=Pack(direction=COLUMN, margin_top=FOOTER_SPACE))

    def open_document(self, title, page):
        """A page of garden's documentation (#391), in a web view that wraps its text, follows its links between pages
        and keeps the footer below it. False when this copy of the app was built without the documentation."""
        path = os.path.join(DOCS, *page.split("/"))
        if not os.path.exists(path):
            return False

        self.document = toga.WebView(style=Pack(flex=1))
        self.document_path = path
        show_file(self.document, path)
        heading = toga.Label(self.fitted(title, font_size=18), style=Pack(font_weight="bold", font_size=18,
                                                                           margin_bottom=MARGIN))
        top = toga.Box(children=[header(), self.back_button(), heading],
                       style=Pack(direction=COLUMN, margin_left=PAGE_MARGIN, margin_right=PAGE_MARGIN,
                                  margin_top=PAGE_MARGIN))
        footer = self.footer()
        footer.style.margin_top = MARGIN
        bottom = toga.Box(children=[footer], style=Pack(direction=COLUMN, margin_left=PAGE_MARGIN,
                                                          margin_right=PAGE_MARGIN, margin_bottom=MARGIN))
        page = toga.Box(children=[top, self.document, bottom], style=Pack(direction=COLUMN, flex=1))

        self.history.append(self.main_window.content)
        self.main_window.content = page
        self.follow_system_back()
        return True

    def go_back(self):
        """Back: to the page this one was opened from; the form, if there's nothing before it. In the documentation,
        Back first retraces the links followed (#391)."""
        if document_went_back(getattr(self, "document", None), self.main_window.content):
            return
        self.document = None
        self.main_window.content = self.history.pop() if self.history else self.form_page
        self.follow_system_back()

    def follow_system_back(self):
        """Android's own Back (the gesture, or the key) does what the Back button does while there's a page to go
        back to; on the form it leaves the app, as usual. Toga's Android back callback; nothing elsewhere."""
        native_app = getattr(self, "_impl", None)
        back_callback = getattr(native_app, "back_callback", None)
        if back_callback is None:
            return

        native_app.android_handleOnBackPressed = self.go_back
        back_callback.setEnabled(bool(self.history))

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
        self.show_extra_fields()
        self.back_to_form()

    def show_extra_fields(self):
        """The fields this kind asks for beyond crop, amount and note (a purchase's item, category, vendor and cost; a
        reading's number), rebuilt when the kind changes (@hesco, 2026-12-19: a purchase needs a vendor and a cost)."""
        for child in list(self.extras.children):
            self.extras.remove(child)
        self.extra_fields = {}

        for detail in notebook.extra_details(self.kind):
            field = self.field_for(detail)
            self.extra_fields[detail.name] = field
            self.extras.add(labelled(notebook.detail_label(detail), field))
            if detail.name == "vendor":
                self.vendor_suggestions = toga.Box(style=Pack(direction=COLUMN))
                self.extras.add(self.vendor_suggestions)

    def field_for(self, detail):
        """A number field for a number, a switch for a yes/no, a button opening the choices for a list, else text."""
        if detail.choices:
            button = toga.Button(detail.choices[0], style=Pack(flex=1))
            button.on_press = lambda widget: self.show_choices(
                notebook.detail_label(detail), [("", list(detail.choices))],
                lambda name: self.pick_choice(button, name))
            return button
        if detail.kind == "number":
            return toga.NumberInput(step=0.01, style=Pack(flex=1))
        if detail.kind == "flag":
            # A button that reads No or Yes, tapped to change: on Android, Toga 0.6 can't build a Switch at all
            # ("Node should be sufficiently initialized to apply its style"), found by the emulator's tests
            # choosing `note` (#388); and it looks like the app's other choices.
            button = toga.Button(NO, on_press=self.flip, style=Pack(flex=1))
            button.yes_or_no = True
            return button
        if detail.name == "vendor":
            return toga.TextInput(placeholder=detail.ask, on_change=self.offer_vendors, style=Pack(flex=1))
        return toga.TextInput(placeholder=detail.ask, style=Pack(flex=1))

    def flip(self, button):
        button.text = NO if button.text == YES else YES

    def pick_choice(self, button, name):
        button.text = name
        self.back_to_form()

    def offer_vendors(self, widget):
        for child in list(self.vendor_suggestions.children):
            self.vendor_suggestions.remove(child)
        typed = widget.value or ""
        for name in notebook.find_vendors(self.data, typed):
            if name == typed:
                continue
            self.vendor_suggestions.add(toga.Button(name, on_press=lambda button, name=name: self.pick_vendor(widget, name),
                                                    style=Pack(margin_top=2)))

    def pick_vendor(self, field, name):
        field.value = name
        for child in list(self.vendor_suggestions.children):
            self.vendor_suggestions.remove(child)

    def extra_values(self):
        values = {}
        for name, field in self.extra_fields.items():
            if getattr(field, "yes_or_no", False):
                values[name] = "yes" if field.text == YES else ""
            elif isinstance(field, toga.Button):
                values[name] = field.text
            else:
                values[name] = field.value
        return values

    def choose_unit(self, widget):
        self.show_choices("Unit", [("", list(notebook.UNITS))], self.pick_unit)

    def pick_unit(self, name):
        self.unit = name
        self.unit_button.text = name
        self.back_to_form()

    def show_choices(self, title, sections, pick):
        """Replace the form with a scrolling page: a heading per section, a full-width button per choice, and Back."""
        rows = []
        for heading, names in sections:
            if heading:
                rows.append(toga.Label(heading, style=Pack(font_weight="bold", margin_top=MARGIN)))
            for name in names:
                rows.append(toga.Button(name, on_press=lambda widget, name=name: pick(name),
                                        style=Pack(height=CHOICE_HEIGHT, margin_top=4)))

        self.open_page(title, rows=rows)

    def back_button(self):
        """Back, first on every page and unlike the other buttons: an arrow, and its own colour (colour is never the
        only cue: @hesco, 2026-12-19, "it should lead, as the very first option ... look different than all the other
        buttons, and it should include an arrow pointing left; maybe in the rtl languages, it ought to point right")."""
        arrow = "→" if reads_right_to_left() else "←"
        return toga.Button("%s  Back" % arrow, on_press=lambda widget: self.go_back(),
                           style=Pack(height=CHOICE_HEIGHT, margin_bottom=MARGIN, font_weight="bold",
                                      background_color=BACK_COLOUR, color="#FFFFFF"))

    def back_to_form(self):
        """Done with the pages over the form (a choice made, an entry saved): the form, with nothing to go back to."""
        self.history.clear()
        self.main_window.content = self.form_page
        self.follow_system_back()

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
        """Record the entry (or, when correcting one, its replacement); say what it lacks, if anything, and clear the
        form for the next one."""
        quantity = self.quantity.value
        entry = notebook.record(
            self.data,
            self.kind,
            happened_on=self.happened_on.value.isoformat() if self.happened_on.value else None,
            crop=self.crop.value.strip(),
            quantity=None if quantity is None else str(quantity),
            unit=self.unit,
            note=self.note.value.strip(),
            replaces=self.replacing,
            extra=self.extra_values(),
        )

        warnings = "; ".join(entry.get("warnings") or [])
        verb = "Corrected" if self.replacing else "Saved"
        self.show_status("%s: %s%s" % (verb, notebook.entry_line(entry), " (%s)" % warnings if warnings else ""))
        self.replacing = None
        self.save_button.text = "Save"
        self.crop.value = ""
        self.quantity.value = None
        self.note.value = ""
        self.show_extra_fields()
        self.show_latest()

    def export(self, widget):
        """Write the log as a file for `garden log import` on the computer, and say where it is."""
        folder = outbox_folder(self.paths.data)
        path = notebook.export(self.data, folder)
        self.show_status("Exported to %s" % path)
        self.back_to_form()

    def show_latest(self):
        """The latest entries, each a button: tap one to correct it, copy it into the form, or withdraw it."""
        for child in list(self.latest.children):
            self.latest.remove(child)

        entries = notebook.recent_entries(self.data)
        if not entries:
            self.latest.add(toga.Label("No entries yet."))
        for entry in entries:
            self.latest.add(toga.Button(notebook.entry_line(entry), on_press=lambda widget, entry=entry: self.open_entry(entry),
                                        style=Pack(margin_top=2)))

    def open_entry(self, entry):
        """What can be done with an entry made: correct it (its replacement takes its place), copy it as a new one,
        or withdraw it. Nothing is deleted: a withdrawn or corrected entry stays in the history (@hesco, 2026-12-19)."""
        def action(label, handler):
            return toga.Button(label, on_press=lambda widget: handler(entry), style=Pack(height=CHOICE_HEIGHT, margin_top=4))

        self.open_page(notebook.entry_line(entry), rows=[
            action("Correct it: change it in the form, Save replaces it", self.correct_entry),
            action("Copy it: a new entry from this one", self.copy_entry),
            action("Withdraw it: it leaves the log, stays in the history", self.withdraw_entry),
        ])

    def fill_form(self, entry):
        values = notebook.form_values(entry)
        self.kind = values["kind"]
        self.kind_button.text = values["kind"]
        self._chosen = {values["crop"]}
        self.crop.value = values["crop"]
        self.quantity.value = values["quantity"]
        if values["unit"]:
            self.unit = values["unit"]
            self.unit_button.text = values["unit"]
        self.note.value = values["note"]
        self.happened_on.value = datetime.date.fromisoformat(values["happened_on"])
        self.show_extra_fields()
        for name, value in values["extra"].items():
            field = self.extra_fields.get(name)
            if getattr(field, "yes_or_no", False):
                field.text = YES if value else NO
            elif isinstance(field, toga.Button):
                field.text = str(value)
            elif field is not None:
                field.value = value

    def correct_entry(self, entry):
        self.fill_form(entry)
        self.replacing = entry["id"]
        self.save_button.text = "Save correction"
        self.show_status("Correcting: %s" % notebook.entry_line(entry))
        self.back_to_form()

    def copy_entry(self, entry):
        self.fill_form(entry)
        self.replacing = None
        self.save_button.text = "Save"
        self.happened_on.value = datetime.date.today()
        self.show_status("Copied; change what differs, then Save")
        self.back_to_form()

    def withdraw_entry(self, entry):
        notebook.withdraw(self.data, entry["id"])
        self.show_status("Withdrawn: %s" % notebook.entry_line(entry))
        self.show_latest()
        self.back_to_form()


def reads_right_to_left(language=None):
    """True when the phone's language is written right to left (Arabic, Hebrew, Persian, Urdu …), so Back points right.
    Android's own setting where it can be read (Chaquopy), else the LANG environment variable."""
    if language is None:
        language = phone_language()
    return language.lower() in RIGHT_TO_LEFT_LANGUAGES


def phone_language():
    try:
        from java.util import Locale
        return str(Locale.getDefault().getLanguage())
    except Exception:
        return (os.environ.get("LANG") or "").split("_")[0].split(".")[0]


def fit_to_width(text, screen_width, font_size=BODY_FONT_SIZE):
    """text wrapped to the letters that fit across screen_width (in Toga's units), inside the page's margins; its own
    line breaks are kept."""
    usable = max(screen_width, NARROWEST_SCREEN) - 2 * PAGE_MARGIN
    letters = max(16, int(usable / (font_size * LETTER_WIDTH_PER_POINT)))
    return "\n".join(textwrap.fill(line, letters, break_on_hyphens=False) if line else "" for line in str(text).split("\n"))


def show_file(web_view, path):
    """A page of the app's own files in a web view. Toga's WebView loads only http(s) URLs, and on Android ignores the
    base URL that would let one page's links reach the next, so on Android the native view loads the file itself,
    after being allowed to read files at all; elsewhere the page's HTML is shown as it is."""
    try:
        native = web_view._impl.native
        settings = native.getSettings()
        settings.setAllowFileAccess(True)
        settings.setBuiltInZoomControls(True)
        settings.setDisplayZoomControls(False)
        # The page the documentation was opened on: Back there leaves, rather than stepping back to the blank page
        # a new web view starts with (the emulator's run caught it, 2026-12-20).
        web_view.first_page = "file://" + path
        native.loadUrl(web_view.first_page)
        return
    except Exception:
        pass

    with open(path, encoding="utf-8") as page:
        web_view.set_content("", page.read())


def document_went_back(web_view, content):
    """Back inside a page of documentation, when a link was followed from it; False when there's nothing to retrace
    (or this isn't Android)."""
    if web_view is None or web_view not in getattr(content, "children", ()):
        return False
    try:
        native = web_view._impl.native
        on_the_first_page = str(native.getUrl()) == getattr(web_view, "first_page", None)
        if native.canGoBack() and not on_the_first_page:
            native.goBack()
            return True
    except Exception:
        pass
    return False


def header():
    """The logo at the top left, and the app's name beside it."""
    return toga.Box(
        children=[
            toga.ImageView(toga.Image(LOGO), style=Pack(width=LOGO_SIZE, height=LOGO_SIZE, margin_right=MARGIN)),
            toga.Label("garden", style=Pack(font_size=20, font_weight="bold")),
        ],
        style=Pack(direction=ROW, align_items="center", margin_bottom=PAGE_MARGIN),
    )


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
