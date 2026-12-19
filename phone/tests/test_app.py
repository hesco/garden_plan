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
def test_choosing_a_kind_opens_a_page_of_buttons_and_comes_back(app):
    app.choose_kind(None)
    page = app.main_window.content.content
    labels = [getattr(child, "text", None) for child in page.children]

    assert "Everyday" in labels and "Care" in labels and "water" in labels
    app.pick_kind("water")
    assert app.kind == "water" and app.kind_button.text == "water"
    assert app.main_window.content is app.form
