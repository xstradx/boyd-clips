"""Watch-back input must describe dissolves without inventing source seconds."""
import importlib.util
from pathlib import Path
import pytest

spec = importlib.util.spec_from_file_location("house_watch", Path(__file__).resolve().parents[1] / "tools/house_watch.py")
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)


def test_overlapping_sting_and_body_do_not_crash_watch_input():
    tl = watch.Timeline({
        "total_s": 65, "parts": {"cold_open": [0, 16.383], "sting": [16.067, 19.309],
        "intro": [19, 19], "body": [19, 60], "outro": [60, 65]},
        "body_src": [[0, 11000], [20, 11020], [40, 11040]], "shots": [[19, 60, "both"]],
    })
    plan = {"cold_open": [11000, 11010], "story": [], "intro": {}}
    assert tl.src_of(19.1) is None  # The dissolve is still in the sting.
    text = watch.watch_input(plan, tl, [], [], [Path("sheet_01.jpg")], [1, 25, 55])
    assert "src transition" in text
    assert "11040" in text
    assert tl.src_of(40) == 11020  # Ordinary body mapping still applies.


@pytest.mark.parametrize("mode", ["narrated", "dialogue", None])
def test_review_describes_only_the_opening_that_was_rendered(mode):
    tl = watch.Timeline({"total_s": 65, "parts": {"cold_open": [0, 10], "sting": [10, 13],
        "intro": [13, 19], "body": [19, 60], "outro": [60, 65]},
        "body_src": [[0, 100], [40, 140]], "shots": []})
    plan = {"cold_open": [100, 110], "intro": {"vo_script": "CASEFILE SCRIPT", "scenes": []}}
    if mode:
        plan["opening"] = {"mode": mode, "script": "NARRATED SETUP", "source_evidence": []}
    text = watch.watch_input(plan, tl, [], [], [Path("sheet.jpg")], [1])
    assert ("CASEFILE SCRIPT" in text) is (mode is None)
    assert ("NARRATED SETUP" in text) is (mode == "narrated")
    assert ("COLD OPEN: source" in text) is (mode != "narrated")
