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

    assert "harvest  Kale (variety TBD)  1.5 lb" in app.latest.value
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
