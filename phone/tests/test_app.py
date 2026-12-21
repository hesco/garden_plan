"""#359: the window builds, and Save and Export reach the notebook. Run with Toga's own backend on the phone, and
with its test backend on a desktop (TOGA_BACKEND=toga_dummy); skipped where Toga isn't installed."""
import os

import pytest

toga = pytest.importorskip("toga")


@pytest.fixture
def app(tmp_path, monkeypatch):
    from garden_phone import app as app_module

    monkeypatch.setattr(app_module.discovery, "look_for_gardens", lambda port: [])
    monkeypatch.setattr(app_module.discovery, "own_address", lambda: "192.168.1.37")

    ensure_garden = app_module.notebook.ensure_garden
    monkeypatch.setattr(app_module.notebook, "ensure_garden", lambda app_data: ensure_garden(tmp_path / "app"))
    monkeypatch.setattr(app_module, "outbox_folder", lambda app_data: str(tmp_path / "outbox"))
    app = app_module.GardenNotebook(formal_name="Garden", app_id="io.github.hesco.garden_phone")
    app.settings_folder = tmp_path / "app"
    return app


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_save_records_and_export_writes(app, tmp_path):
    app.pick_kind("harvest")
    app.crop.value = "Kale (variety TBD)"
    app.quantity.value = 1.5
    app.pick_unit("lb")
    app.save(None)

    assert any("harvest  Kale (variety TBD)  1.5 lb" in child.text for child in app.latest.children)
    app.export(None)
    assert shown(app.status).startswith("Exported to ")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_choosing_a_kind_goes_group_first_then_kinds(app):
    app.choose_kind(None)
    groups = [getattr(child, "text", None) for child in app.main_window.content.content.children]
    assert "Everyday" in groups and "Care" in groups and "water" not in groups

    app.choose_kind_in("Care")
    kinds = [getattr(child, "text", None) for child in app.main_window.content.content.children]
    assert "water" in kinds and "harvest" not in kinds

    app.pick_kind("water")
    assert app.kind == "water" and app.kind_button.text == "water"
    assert app.main_window.content is app.form_page


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_typing_a_crop_offers_varieties_and_tapping_one_fills_it(app):
    app.crop.value = "squa"
    app.offer_varieties(app.crop)
    offered = [child.text for child in app.crop_suggestions.children]
    assert offered and all("squa" in name.lower() for name in offered)

    app.pick_variety(offered[0])
    assert app.crop.value == offered[0]
    assert list(app.crop_suggestions.children) == []


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_the_form_scrolls_so_the_keyboard_never_hides_it(app):
    assert isinstance(app.form_scroll, toga.ScrollContainer)
    assert app.form_scroll.content is app.form
    assert app.main_window.content.children == [app.status, app.form_scroll]


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_tapping_an_entry_offers_correct_copy_and_withdraw(app):
    app.pick_kind("harvest")
    app.crop.value = "Kale (variety TBD)"
    app.quantity.value = 15
    app.pick_unit("lb")
    app.save(None)
    entry = app_entries(app)[0]

    app.open_entry(entry)
    labels = [getattr(child, "text", "") for child in app.main_window.content.content.children]
    assert any(label.startswith("Correct it") for label in labels)
    assert any(label.startswith("Copy it") for label in labels)
    assert any(label.startswith("Withdraw it") for label in labels)

    app.correct_entry(entry)
    assert app.replacing == entry["id"] and app.save_button.text == "Save correction"
    app.quantity.value = 1.5
    app.save(None)
    assert shown(app.status).startswith("Corrected:")
    assert [e["quantity"] for e in app_entries(app)] == [1.5]

    app.withdraw_entry(app_entries(app)[0])
    assert app_entries(app) == []



def shown(label):
    """A label's text as read: the app wraps it to the screen (#388), so line breaks read as spaces."""
    return " ".join(label.text.split())

def app_entries(app):
    from garden_phone import notebook
    return notebook.recent_entries(app.data)


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_choosing_purchase_shows_vendor_and_cost_fields(app):
    app.pick_kind("purchase")
    assert set(app.extra_fields) == {"item", "category", "vendor", "cost"}

    app.extra_fields["item"].value = "Kale seeds"
    app.extra_fields["vendor"].value = "Baker Creek Heirloom Seeds"
    app.extra_fields["cost"].value = 3.25
    app.save(None)
    assert shown(app.status).startswith("Saved:")

    app.pick_kind("harvest")
    assert app.extra_fields == {}


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_the_logo_sits_at_the_top_left_with_space_around_the_page(app):
    from garden_phone import app as app_module

    first = app.form.children[0]
    assert isinstance(first.children[0], toga.ImageView)
    assert os.path.isfile(app_module.LOGO)
    assert app.form.style.margin_top == app_module.PAGE_MARGIN


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_back_comes_first_with_an_arrow(app):
    app.choose_kind(None)
    first = app.main_window.content.content.children[1]
    assert first.text.endswith("Back") and first.text[0] in "←→"


def test_back_points_right_in_right_to_left_languages(monkeypatch):
    from garden_phone import app as app_module

    assert app_module.reads_right_to_left("ar")
    assert app_module.reads_right_to_left("he")
    assert not app_module.reads_right_to_left("en")

    monkeypatch.setattr(app_module, "phone_language", lambda: "fa")
    assert app_module.reads_right_to_left()


MENU_ORDER = [
    "Garden log",
    "Due this week",
    "View plan",
    "Sync desktop with phone",
    "Wish list",
    "Documentation",
    "Configuration",
    "garden-plan, the desktop app, explained",
    "About",
]


def page_texts(app):
    """Each line of the page as read: the app wraps text to the screen (#388), so line breaks read as spaces."""
    return [" ".join(getattr(child, "text", "").split()) for child in app.main_window.content.content.children]


def menu_command(app, title):
    return next(command for command in app.commands if getattr(command, "text", "") == title)


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_the_menu_lists_every_entry_in_order(app):
    titles = [command.text for command in app.commands if command.group == toga.Group.COMMANDS]
    assert titles == MENU_ORDER
    assert not any(getattr(command, "text", "").startswith("About Garden") for command in app.commands)


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
@pytest.mark.parametrize("title", MENU_ORDER[1:])
def test_each_menu_page_leads_with_back_and_back_returns_to_the_form(app, title):
    menu_command(app, title).action()

    texts = page_texts(app)
    assert texts[1].endswith("Back") and title in texts
    app.go_back()
    assert app.main_window.content is app.form_page


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_garden_log_in_the_menu_goes_straight_back_to_the_form_from_any_page(app):
    """@hesco, 2026-12-21 01:46: "I need a direct way back to the logging tool straight from the 3-dot menu"."""
    menu_command(app, "Configuration").action()
    app.choose_kind(None)
    menu_command(app, "Garden log").action()

    assert app.main_window.content is app.form_page
    assert app.history == []


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_back_returns_to_the_page_the_menu_was_opened_from(app):
    app.choose_kind(None)
    groups_page = app.main_window.content
    menu_command(app, "Wish list").action()
    app.go_back()
    assert app.main_window.content is groups_page

    app.choose_kind_in("Care")
    app.go_back()
    assert app.main_window.content is groups_page
    app.go_back()
    assert app.main_window.content is app.form_page


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_entries_not_built_yet_say_so_and_name_their_ticket(app):
    menu_command(app, "Wish list").action()
    texts = " ".join(page_texts(app))
    assert "Excuse our dust" in texts and "#389" in texts
    buttons = [child for child in app.main_window.content.content.children if isinstance(child, toga.Button)]
    assert len(buttons) == 1


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_about_and_the_desktop_explained_have_their_words(app):
    menu_command(app, "About").action()
    assert "A Garden notebook that works with no network." in page_texts(app)
    app.go_back()
    menu_command(app, "garden-plan, the desktop app, explained").action()
    assert "Excuse our dust" not in " ".join(page_texts(app))


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_export_lives_on_sync_not_on_the_form_or_in_the_menu(app):
    save_row = next(child for child in app.form.children if app.save_button in getattr(child, "children", []))
    assert len(save_row.children) == 1
    assert not any(getattr(child, "text", "").endswith("Export the log") for child in app.form.children)
    assert all(command.text != "Export the log" for command in app.commands)

    menu_command(app, "Sync desktop with phone").action()
    export = next(child for child in app.main_window.content.content.children
                  if getattr(child, "text", "").endswith("Export the log"))
    export.on_press()
    assert shown(app.status).startswith("Exported to ")
    assert app.main_window.content is app.form_page


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_a_yes_or_no_field_is_a_button_that_flips_and_saves(app):
    app.pick_kind("note")
    flag = app.extra_fields["next_season"]
    assert flag.text == "No" and app.extra_values()["next_season"] == ""

    flag.on_press()
    assert flag.text == "Yes" and app.extra_values()["next_season"] == "yes"
    assert not any(isinstance(field, toga.Switch) for field in app.extra_fields.values())


def test_text_is_wrapped_to_the_screen_as_labels_wont():
    from garden_phone.app import fit_to_width

    paragraph = "garden keeps your plan and your notes about the garden on your own computer, not on anyone's server."
    wrapped = fit_to_width(paragraph, 412)

    assert wrapped.replace("\n", " ") == paragraph
    assert max(len(line) for line in wrapped.split("\n")) < len(paragraph)
    assert all(len(line) <= 37 for line in wrapped.split("\n"))
    assert fit_to_width("one\n\ntwo", 412) == "one\n\ntwo"


def found(name, last_number):
    from garden_phone import discovery

    return discovery.Found("192.168.1.%d" % last_number, 8000, name, "marcus012", "0.40.0")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_sync_says_which_port_it_scans_and_links_to_configuration(app):
    menu_command(app, "Sync desktop with phone").action()
    texts = page_texts(app)
    assert "Looking for garden on port 8000 at 192.168.1.1 to 192.168.1.254." in texts
    assert "Change the port: Configuration" in texts

    configuration = next(child for child in app.main_window.content.content.children
                         if getattr(child, "text", "") == "Change the port: Configuration")
    configuration.on_press()
    assert "Configuration" in page_texts(app)
    app.go_back()
    assert "Sync desktop with phone" in page_texts(app)


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_one_garden_found_is_used_several_are_offered_none_says_how(app, tmp_path):
    from garden_phone import settings

    menu_command(app, "Sync desktop with phone").action()

    app.show_found(8000, [])
    assert "No garden answered on port 8000" in shown(app.sync_status) and "garden server run" in shown(app.sync_status)

    app.show_found(8000, [found("Kitchen garden", 20)])
    assert shown(app.sync_status) == "Found Kitchen garden, on marcus012 (192.168.1.20:8000)."
    assert settings.load(tmp_path / "app")["desktop"] == "http://192.168.1.20:8000"

    app.show_found(8000, [found("Kitchen garden", 20), found("Orchard", 31)])
    choices = [child.text for child in app.sync_found.children]
    assert choices == ["Kitchen garden, on marcus012 (192.168.1.20:8000)", "Orchard, on marcus012 (192.168.1.31:8000)"]
    app.sync_found.children[1].on_press()
    assert settings.load(tmp_path / "app")["desktop"] == "http://192.168.1.31:8000"


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_configuration_changes_the_port_the_sync_scans(app, tmp_path):
    from garden_phone import settings

    menu_command(app, "Configuration").action()
    app.port_field.value = 8123
    app.save_configuration()
    assert shown(app.configuration_status) == "Saved: port 8123."
    assert settings.load(tmp_path / "app")["sync_port"] == 8123

    app.port_field.value = None
    app.save_configuration()
    assert settings.load(tmp_path / "app")["sync_port"] == 8123

    app.go_back()
    menu_command(app, "Sync desktop with phone").action()
    assert "Looking for garden on port 8123 at 192.168.1.1 to 192.168.1.254." in page_texts(app)


def footer_of(content):
    return content.children[-1]


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
@pytest.mark.parametrize("title", [title for title in MENU_ORDER if title != "Export the log"] + ["the form"])
def test_every_page_ends_with_the_three_line_footer(app, title):
    if title != "the form":
        menu_command(app, title).action()
        page = app.main_window.content.content
    else:
        page = app.form
    lines = [child.text for child in footer_of(page).children]

    assert len(lines) == 3
    assert "free and open source" in lines[0]
    assert lines[1].startswith("Glad of it? Share your appreciation")
    assert lines[2].startswith("Questions, ideas, something broken?")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_the_footer_links_open_their_pages(app, monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url))
    footer = footer_of(app.form)
    footer.children[1].on_press()
    footer.children[2].on_press()
    assert opened[0].endswith("docs/app/funding.md") and opened[1].endswith("docs/app/feedback.md")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_a_build_adds_footer_lines_from_a_file_outside_the_repository(app, tmp_path, monkeypatch):
    from garden_phone import app as app_module

    (tmp_path / "footer_extra.txt").write_text("Concierge: A. Gardener\n555-0100\n", encoding="utf-8")
    monkeypatch.setattr(app_module, "RESOURCES", str(tmp_path))
    menu_command(app, "About").action()
    lines = [child.text for child in footer_of(app.main_window.content.content).children]
    assert lines[3:] == ["Concierge: A. Gardener", "555-0100"]


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_documentation_opens_the_phones_index_in_a_web_view_with_back_first(app, tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    (docs / "app" / "phone").mkdir(parents=True)
    (docs / "app" / "phone" / "INDEX.html").write_text("<h1>garden's documentation, on your phone</h1>")
    (docs / "app" / "phone" / "desktop_explained.html").write_text("<h1>garden-plan explained</h1>")
    from garden_phone import app as app_module

    monkeypatch.setattr(app_module, "DOCS", str(docs))

    menu_command(app, "Documentation").action()
    top, document, bottom = app.main_window.content.children
    assert isinstance(document, toga.WebView)
    assert app.document_path.endswith(os.path.join("app", "phone", "INDEX.html"))
    assert top.children[1].text.endswith("Back")
    assert len(bottom.children[0].children) == 3

    app.go_back()
    assert app.main_window.content is app.form_page

    menu_command(app, "garden-plan, the desktop app, explained").action()
    assert app.document_path.endswith(os.path.join("app", "phone", "desktop_explained.html"))


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_without_the_built_documentation_the_page_says_where_to_read_it(app, tmp_path, monkeypatch):
    from garden_phone import app as app_module

    monkeypatch.setattr(app_module, "DOCS", str(tmp_path / "not-built"))
    menu_command(app, "Documentation").action()
    assert any("built without garden's documentation" in text.replace("\n", " ") for text in page_texts(app))


def test_back_on_the_documentations_first_page_leaves_it_rather_than_stepping_back_inside():
    from garden_phone.app import document_went_back

    class NativeWebView:
        def __init__(self, url, can_go_back):
            self.url = url
            self.can_go_back = can_go_back
            self.went_back = False

        def getUrl(self):
            return self.url

        def canGoBack(self):
            return self.can_go_back

        def goBack(self):
            self.went_back = True

    class Impl:
        pass

    class WebView:
        pass

    first = "file:///app/docs/app/phone/INDEX.html"
    web_view = WebView()
    web_view.first_page = first
    web_view._impl = Impl()
    page = type("Page", (), {"children": [web_view]})()

    web_view._impl.native = NativeWebView(first, can_go_back=True)
    assert document_went_back(web_view, page) is False

    web_view._impl.native = NativeWebView("file:///app/docs/app/install_phone.html", can_go_back=True)
    assert document_went_back(web_view, page) is True
    assert web_view._impl.native.went_back
