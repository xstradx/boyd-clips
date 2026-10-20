"""house_prep starts the long-form from a Short the editor held (2026-10-04, pizza sequel): the case and source come
from FAILED.json + package_input.json when there is no manifest."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_prep as hp  # noqa: E402
from source_contract_fixture import historical_fixture


def test_a_held_short_folder_is_enough_for_the_long_form(tmp_path):
    sec = tmp_path / "XiWwYFPhPn0_10206_10182.00-10725.00.mp4"
    sec.write_bytes(b"x")
    (tmp_path / (sec.name + ".section.json")).write_text(json.dumps({"t0_source_s": 10182.0,
                                                                    "section_window_s": [10182.0, 10725.0]}))
    rv = tmp_path / "2026-07-21_XiWwYFPhPn0_10206_short_only"
    rv.mkdir()
    (rv / "speakers_words.json").write_text("[]")
    (rv / "FAILED.json").write_text(json.dumps({"status": "held", "case_key": "XiWwYFPhPn0:10206",
                                                "case": {"start_s": 10206, "end_s": 10697},
                                                "error": "no usable edit"}))
    legacy = historical_fixture({'case': 'XiWwYFPhPn0:10206', 'source': str(sec), 'offset': 10182.0,
                                 'speakers_words': str(rv / 'speakers_words.json')})
    (rv / "package_input.json").write_text(json.dumps({"case_key": "XiWwYFPhPn0:10206", "section": str(sec),
                                                       "offset": 10182.0, "legacy_source_evidence": legacy}))
    c = hp.resolve_case(str(rv))
    assert c["case_window"] == [10206.0, 10697.0] and c["offset"] == 10182.0 and c["source"] == sec
    assert c["case_key"] == "XiWwYFPhPn0:10206" and c["manifest"]["held_short"] == "no usable edit"
