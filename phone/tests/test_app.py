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
    app.entry_type.value = "harvest"
    app.crop.value = "Kale (variety TBD)"
    app.quantity.value = 1.5
    app.unit.value = "lb"
    app.save(None)

    assert "harvest  Kale (variety TBD)  1.5 lb" in app.latest.value
    app.export(None)
    assert app.status.text.startswith("Exported to ")


@pytest.mark.skipif(os.environ.get("TOGA_BACKEND") != "toga_dummy", reason="needs Toga's test backend on a desktop")
def test_choosing_a_group_fills_the_kind_menu(app):
    assert list(app.entry_type.items)[0].value == "harvest"

    app.entry_group.value = "Care"
    app.show_kinds_of_group(app.entry_group)

    kinds = [item.value for item in app.entry_type.items]
    assert "water" in kinds and "harvest" not in kinds
