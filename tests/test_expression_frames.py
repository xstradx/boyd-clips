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
    mod.boyd_displeased = lambda shapes: score(shapes, "boyd_displeased")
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


# Measured on the crowbar hearing (2ke8yWbgfnk, Boyd tile, MediaPipe), 2026-09-28.
# BEFORE_PICK is what max(displeased, yelling) chose (t5714.7): talking, inner
# brows up, eyes turned aside. TALKING is t5668.7, the old top score (yelling
# 0.212). PRESSED is t5628.7: lips pressed, facing the camera.
BEFORE_PICK = {"browDownLeft": 0.004, "browDownRight": 0.002, "browInnerUp": 0.526, "eyeBlinkLeft": 0.096,
               "eyeBlinkRight": 0.009, "eyeLookOutLeft": 0.455, "eyeLookOutRight": 0.013, "eyeSquintLeft": 0.068,
               "eyeSquintRight": 0.129, "jawOpen": 0.028, "mouthFrownLeft": 0.022, "mouthFrownRight": 0.027,
               "mouthLowerDownLeft": 0.184, "mouthLowerDownRight": 0.162, "mouthPressLeft": 0.013,
               "mouthPressRight": 0.004, "mouthRollLower": 0.002, "mouthStretchLeft": 0.271,
               "mouthStretchRight": 0.147}
TALKING = {"browDownLeft": 0.068, "browDownRight": 0.093, "browInnerUp": 0.004, "eyeBlinkLeft": 0.169,
           "eyeBlinkRight": 0.102, "eyeLookOutLeft": 0.053, "eyeLookOutRight": 0.069, "eyeSquintLeft": 0.257,
           "eyeSquintRight": 0.445, "jawOpen": 0.106, "mouthLowerDownLeft": 0.678, "mouthLowerDownRight": 0.674,
           "mouthPressLeft": 0.018, "mouthPressRight": 0.023, "mouthRollLower": 0.001, "mouthStretchLeft": 0.092,
           "mouthStretchRight": 0.125}
PRESSED = {"browDownLeft": 0.031, "browDownRight": 0.041, "browInnerUp": 0.017, "eyeBlinkLeft": 0.16,
           "eyeBlinkRight": 0.066, "eyeLookOutLeft": 0.215, "eyeLookOutRight": 0.047, "eyeSquintLeft": 0.109,
           "eyeSquintRight": 0.34, "jawOpen": 0.001, "mouthFrownLeft": 0.001, "mouthFrownRight": 0.002,
           "mouthLowerDownRight": 0.001, "mouthPressLeft": 0.195, "mouthPressRight": 0.057, "mouthRollLower": 0.008,
           "mouthStretchLeft": 0.028, "mouthStretchRight": 0.397}


def _real_expression():
    sys.path.insert(0, str(thumbnail.ROOT / "tools"))
    import importlib
    import expression
    return importlib.reload(expression)


def test_boyd_displeased_prefers_pressed_lips_over_talking_and_looking_away():
    E = _real_expression()
    old = lambda s: max(E.score(s, "displeased"), E.score(s, "yelling"))
    assert old(TALKING) > old(PRESSED)                         # the old scorer rewarded speech
    assert E.boyd_displeased(PRESSED) > E.boyd_displeased(TALKING) > 0
    assert E.boyd_displeased(BEFORE_PICK) == 0.0              # eyeLookOutLeft 0.455 > 0.35: vetoed
    assert E.boyd_displeased({**PRESSED, "eyeLookOutLeft": 0.36}) == 0.0


def test_raised_inner_brows_cost_boyd_displeased():
    E = _real_expression()
    pout = {**PRESSED, "mouthFrownLeft": 0.39, "mouthFrownRight": 0.39}
    assert E.boyd_displeased(pout) > E.boyd_displeased({**pout, "browInnerUp": 0.73})
    # a pout under raised inner brows (t5710.2's shape) no longer outranks pressed lips
    assert E.boyd_displeased({**pout, "browInnerUp": 0.73}) < E.boyd_displeased(PRESSED)
