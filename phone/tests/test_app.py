"""#359: the window builds, and Save and Export reach the notebook. Run with Toga's own backend on the phone, and
with its test backend on a desktop (TOGA_BACKEND=toga_dummy); skipped where Toga isn't installed."""
import os

import pytest

toga = pytest.importorskip("toga")


@pytest.fixture
def app(tmp_path, monkeypatch):
    from garden_phone import app as app_module

    ensure_garden = app_module.notebook.ensure_garden
    monkeypatch.setattr(app_module.notebook, "ensure_garden", lambda app_data: ensure_garden(tmp_path / "app"))
    monkeypatch.setattr(app_module, "outbox_folder", lambda app_data: str(tmp_path / "outbox"))
    return app_module.GardenNotebook(formal_name="Garden", app_id="io.github.hesco.garden_phone")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_save_records_and_export_writes(app, tmp_path):
    app.pick_kind("harvest")
    app.crop.value = "Kale (variety TBD)"
    app.quantity.value = 1.5
    app.pick_unit("lb")
    app.save(None)

    assert any("harvest  Kale (variety TBD)  1.5 lb" in child.text for child in app.latest.children)
    app.export(None)
    assert app.status.text.startswith("Exported to ")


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
    assert isinstance(app.main_window.content, toga.ScrollContainer)
    assert app.main_window.content.content is app.form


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
    assert app.status.text.startswith("Corrected:")
    assert [e["quantity"] for e in app_entries(app)] == [1.5]

    app.withdraw_entry(app_entries(app)[0])
    assert app_entries(app) == []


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
    assert app.status.text.startswith("Saved:")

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
