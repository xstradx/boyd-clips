"""Rejoining an overlapping flow intro/body must not replay the first court words."""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import house_arc as ha


def _parts():
    # Actual frame boundaries from the Hudgins final delivered on 2026-10-12.
    common = {"file": Path("house_longform.mp4"), "flow_join": True, "spec": {}}
    intro = dict(copy.deepcopy(common), id="intro", slice="intro", lo=291/30, hi=860/30, n=569)
    body = dict(copy.deepcopy(common), id="body", slice="body", lo=844/30, hi=24436/30, n=23592, body0=844/30)
    return intro, body


def test_flow_intro_body_preserves_transition_and_plays_each_source_frame_once():
    intro, body = _parts()
    before = copy.deepcopy(body)
    ha.trim_repeated_flow_head(intro, body)
    intro_frames = set(range(round(intro["lo"]*30), round(intro["hi"]*30)))
    body_frames = set(range(round(body["lo"]*30), round(body["hi"]*30)))
    assert not intro_frames.intersection(body_frames)
    assert intro_frames.union(body_frames) == set(range(291, 24436))
    assert body["n"] == before["n"] - 16
    assert body["lo"] == pytest.approx(intro["hi"])
    assert body["body0"] == before["body0"]


@pytest.mark.parametrize("change", ["other_file", "explicit_body_range", "explicit_intro_range", "body_replay", "concat", "contiguous"])
def test_other_edits_keep_their_authored_ranges(change):
    intro, body = _parts()
    if change == "other_file": body["file"] = Path("other.mp4")
    elif change == "explicit_body_range": body["spec"]["range"] = [0, 10]
    elif change == "explicit_intro_range": intro["spec"]["range"] = [0, 10]
    elif change == "body_replay": intro["slice"] = "body"
    elif change == "concat": body["flow_join"] = False
    elif change == "contiguous": body["lo"] = intro["hi"]
    before = copy.deepcopy(body)
    ha.trim_repeated_flow_head(intro, body)
    assert body == before
