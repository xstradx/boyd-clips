"""short_tiles name labels on the backpack hearing TI8CT3gNQhk:6771 (2026-10-12).

The first Short put "Brenna-CourtReporter" on top by speaking score. The labels below are the OCR the
pipeline itself recorded for that run (short_render_result.json, short_editor.tiles.candidates).
"""
from boydclips.short_tiles import COURTROOM_LABEL, NON_DEFENDANT_LABEL, _name_matches

LABELS = {
    "boyd": "Judge Boyd",
    "defendant": "187th Hudgins",
    "reporter": "Brenna-CourtReporter",
    "prosecutor": "aytlyn Wilkes  701",
    "attorney": "Kristine McDonald, risha HA",
}


def excluded(label: str) -> bool:
    return bool(NON_DEFENDANT_LABEL.search(label)) and not COURTROOM_LABEL.search(label)


def test_court_reporter_label_is_excluded_with_or_without_a_space():
    assert excluded("Brenna-CourtReporter")
    assert excluded("Brenna Court Reporter")
    assert not excluded("187th Hudgins")          # the courtroom camera prefix is not a role
    assert not excluded("187th District Court")


def test_only_the_defendant_tile_matches_the_records_name():
    name = "Trisha Hudgins"
    hits = [k for k, label in LABELS.items() if _name_matches(label, name)]
    assert hits == ["defendant"]   # the attorney's "..., Trisha H" part names her client, not the camera owner


def test_no_name_matches_nothing():
    assert not any(_name_matches(label, "") for label in LABELS.values())
