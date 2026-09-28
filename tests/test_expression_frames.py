"""Frame choice by face (Nathan 2026-09-28: Boyd upset/angry/displeased, the
defendant fitting the title). Blendshapes are faked per frame; ffmpeg is real."""
import subprocess
import sys
import types

import pytest

from boydclips import thumbnail


@pytest.fixture
def video(tmp_path):
    out = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc2=s=320x180:r=10:d=6", "-c:v", "libx264", str(out)], check=True)
    return out


def _fake_expression(boyd_peak, def_peak, def_profile_seen):
    """blendshapes() is called Boyd tile then defendant tile, frame by frame, so
    the call count gives the role and the frame index."""
    n = {"calls": 0}
    mod = types.ModuleType("expression")
    mod.PROFILES = {"displeased": [], "yelling": [], "nervous": [], "serious": [], "smug": []}
    mod.profile_for = lambda headline: "serious"

    def blendshapes(bgr):
        k = n["calls"]
        n["calls"] += 1
        return [{"box": (0, 0, 10, 10),
                 "shapes": {"role": "boyd" if k % 2 == 0 else "defendant", "i": k // 2}}]
    mod.blendshapes = blendshapes

    def score(shapes, profile):
        if shapes["role"] == "defendant":
            def_profile_seen.append(profile)
        if profile == "yelling":
            return 0.0
        peak = boyd_peak if shapes["role"] == "boyd" else def_peak
        return 0.5 if shapes["i"] == peak else 0.05
    mod.score = score
    return mod


def test_each_person_gets_their_own_best_moment(tmp_path, video, monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "expression", _fake_expression(3, 8, seen))
    work = tmp_path / "w"
    work.mkdir()
    crops = {"boyd": (160, 180, 0, 0), "defendant": (160, 180, 160, 0)}
    case = {"start_s": 0, "end_s": 6, "banger": {"start_s": 1.0, "end_s": 4.0},
            "defendant_look": "nervous"}
    got = thumbnail.expressive_frames(video, 0.0, case, crops, work, {"expression_fps": 2})
    assert got["defendant_profile"] == "nervous" and set(seen) == {"nervous"}
    assert got["boyd"]["video_s"] == pytest.approx(0.0 + 3 / 2)    # frame 3 at 2 fps from t=0
    assert got["defendant"]["video_s"] == pytest.approx(8 / 2)
    assert got["boyd"]["video_s"] != got["defendant"]["video_s"]


def test_unknown_look_falls_back_to_the_title_words(tmp_path, video, monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "expression", _fake_expression(1, 1, seen))
    work = tmp_path / "w"
    work.mkdir()
    crops = {"boyd": (160, 180, 0, 0), "defendant": (160, 180, 160, 0)}
    got = thumbnail.expressive_frames(video, 0.0, {"start_s": 0, "end_s": 6, "hook_start_s": 3,
                                                    "defendant_look": "bored"}, crops, work, {})
    assert got["defendant_profile"] == "serious"
