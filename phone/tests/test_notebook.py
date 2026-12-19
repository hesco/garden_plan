"""#359: the phone's notebook makes its garden, records entries with garden's own code, lists and exports them."""
import datetime
import json

import pytest

from garden import journal
from garden_phone import notebook


@pytest.fixture
def data(tmp_path):
    return notebook.ensure_garden(tmp_path / "app")


def test_the_garden_is_made_once(tmp_path):
    first = notebook.ensure_garden(tmp_path / "app")
    notebook.record(first, "note", note="made once")
    again = notebook.ensure_garden(tmp_path / "app")

    assert again == first
    assert notebook.recent(again)[0].endswith("note  made once")


def test_a_harvest_keeps_its_crop_amount_and_note(data):
    entry = notebook.record(data, "harvest", happened_on="2026-12-18", crop="Kale (variety TBD)",
                            quantity="1.5", unit="lb", note="first cut")

    assert entry["entry_type"] == "harvest"
    assert entry["source"] == "phone"
    assert notebook.recent(data) == ["2026-12-18  harvest  Kale (variety TBD)  1.5 lb  first cut"]


def test_a_kind_with_no_crop_detail_keeps_the_crop_in_its_note(data):
    notebook.record(data, "water", happened_on="2026-12-18", crop="tomatoes", note="deep soak")

    assert notebook.recent(data) == ["2026-12-18  water  tomatoes: deep soak"]


def test_missing_details_warn_never_refuse(data):
    entry = notebook.record(data, "harvest", happened_on="2026-12-18", crop="Kale (variety TBD)")

    assert entry["warnings"]
    assert len(notebook.recent(data)) == 1


def test_newest_first(data):
    notebook.record(data, "note", happened_on="2026-12-01", note="older")
    notebook.record(data, "note", happened_on="2026-12-18", note="newer")

    assert [line.split("  ")[-1] for line in notebook.recent(data)] == ["newer", "older"]


def test_the_everyday_kinds_come_first_and_none_is_lost():
    names = notebook.entry_type_names()

    assert names[:2] == ["harvest", "direct-sow"]
    assert sorted(names) == sorted(journal.ENTRY_TYPES)


def test_the_export_is_what_garden_log_import_reads(data, tmp_path):
    notebook.record(data, "harvest", happened_on="2026-12-18", crop="Kale (variety TBD)", quantity="2", unit="lb")
    now = datetime.datetime(2026, 12, 18, 19, 3, 12, tzinfo=datetime.timezone.utc)

    path = notebook.export(data, str(tmp_path / "outbox"), now=now)

    assert path.endswith("garden-log_phone_20261218T190312Z.json")
    with open(path, encoding="utf-8") as export_file:
        document = json.load(export_file)
    assert document["format"] == "garden-log"
    assert [entry["entry_type"] for entry in document["entries"]] == ["harvest"]


def test_every_kind_is_in_a_group_and_everyday_comes_first():
    groups = notebook.entry_groups()
    in_groups = {name for title in groups[1:] for name in notebook.entry_types_in(title)}

    assert groups[0] == notebook.EVERYDAY
    assert in_groups == set(notebook.journal.ENTRY_TYPES)
    assert notebook.entry_types_in(notebook.EVERYDAY)[0] == "harvest"
    assert all(len(notebook.entry_types_in(title)) <= 12 for title in groups)


def test_typing_finds_the_gardens_varieties(data):
    found = notebook.find_varieties(data, "squa")

    assert found, "the shipped varieties include squashes"
    assert all("squa" in name.lower() for name in found)
    assert len(found) <= 8
    assert notebook.find_varieties(data, "") == []
    assert notebook.find_varieties(data, "zzzz no such crop") == []


def test_every_word_typed_must_match(data):
    found = notebook.find_varieties(data, "summer squash")

    assert found and all("summer" in name.lower() and "squash" in name.lower() for name in found)


def test_a_withdrawn_entry_leaves_the_log_and_a_correction_replaces_it(data):
    wrong = notebook.record(data, "harvest", crop="Kale (variety TBD)", quantity="15", unit="lb")
    notebook.withdraw(data, wrong["id"])
    assert all(entry["id"] != wrong["id"] for entry in notebook.recent_entries(data))

    first = notebook.record(data, "harvest", crop="Kale (variety TBD)", quantity="1.5", unit="lb")
    fixed = notebook.record(data, "harvest", crop="Kale (variety TBD)", quantity="2.5", unit="lb", replaces=first["id"])
    ids = [entry["id"] for entry in notebook.recent_entries(data)]
    assert fixed["id"] in ids and first["id"] not in ids


def test_form_values_bring_an_entry_back_into_the_form(data):
    entry = notebook.record(data, "harvest", crop="Kale (variety TBD)", quantity="1.5", unit="lb", note="first cut")
    values = notebook.form_values(notebook.recent_entries(data)[0])

    assert values["kind"] == "harvest" and values["crop"] == "Kale (variety TBD)"
    assert values["unit"] == "lb" and values["note"] == "first cut"


def test_a_purchase_asks_for_item_category_vendor_and_cost(data):
    names = [detail.name for detail in notebook.extra_details("purchase")]
    assert names == ["item", "category", "vendor", "cost"]
    assert [detail.name for detail in notebook.extra_details("harvest")] == []


def test_a_purchase_keeps_its_vendor_and_cost(data):
    entry = notebook.record(data, "purchase", crop="Kale (variety TBD)", quantity="200", unit="seeds",
                            extra={"item": "Kale seeds", "category": "seed", "vendor": "Baker Creek Heirloom Seeds",
                                   "cost": "3.25"})
    values = notebook.form_values(notebook.recent_entries(data)[0])

    assert values["extra"]["vendor"] == "Baker Creek Heirloom Seeds"
    assert float(values["extra"]["cost"]) == 3.25
    assert not entry.get("warnings")


def test_typing_finds_the_gardens_vendors(data):
    found = notebook.find_vendors(data, "baker")
    assert found and all("baker" in name.lower() for name in found)
