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

    def boyd_look(shapes, away_eye):
        mod.away_eyes.add(away_eye)
        return score(shapes, "boyd_look")
    mod.away_eyes = set()
    mod.boyd_look = boyd_look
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
    # Boyd's tile is the LEFT one here, so eyes away from the defendant are screen-left
    assert sys.modules["expression"].away_eyes == {"eyeLookOutLeft"}


def test_unknown_look_falls_back_to_the_title_words(tmp_path, video, monkeypatch):
    seen = []
    monkeypatch.setitem(sys.modules, "expression", _fake_expression(1, 1, seen))
    work = tmp_path / "w"
    work.mkdir()
    crops = {"boyd": (160, 180, 0, 0), "defendant": (160, 180, 160, 0)}
    got = thumbnail.expressive_frames(video, 0.0, {"start_s": 0, "end_s": 6, "hook_start_s": 3,
                                                    "defendant_look": "bored"}, crops, work, {})
    assert got["defendant_profile"] == "serious"


# Saved vectors, measured 2026-09-29 (research/thumb_frames/scan_faces.py, 2 fps,
# MediaPipe on the Boyd / defendant tile). Only the shapes the scorers read.
# APPROVED: the Moore frames behind the thumbnail Nathan called "really good".
MOORE_SENTENCE = {'_lipGap': 0.006, '_turned': 0.011, 'browDownLeft': 0.095, 'browDownRight': 0.028,
                  'browInnerUp': 0.021, 'eyeBlinkLeft': 0.04, 'eyeBlinkRight': 0.047, 'eyeLookOutLeft': 0.568,
                  'eyeLookOutRight': 0.003, 'mouthPressLeft': 0.012, 'eyeSquintLeft': 0.301,
                  'eyeSquintRight': 0.204, 'jawOpen': 0.003}                               # t8288.5
MOORE_HOOK = {'_lipGap': 0.055, '_turned': 0.302, 'browDownLeft': 0.051, 'browDownRight': 0.012,
              'browInnerUp': 0.025, 'eyeBlinkLeft': 0.321, 'eyeBlinkRight': 0.071, 'eyeLookOutLeft': 0.721,
              'eyeLookOutRight': 0.002, 'mouthPressLeft': 0.025, 'mouthPressRight': 0.002,
              'mouthStretchLeft': 0.088, 'mouthStretchRight': 0.336, 'jawOpen': 0.007}   # t7955
MOORE_MIDWORD = {'_lipGap': 0.091, '_turned': 0.061, 'browDownLeft': 0.041, 'browDownRight': 0.079,
                 'browInnerUp': 0.005, 'eyeBlinkLeft': 0.105, 'eyeBlinkRight': 0.285, 'eyeLookOutLeft': 0.527,
                 'eyeLookOutRight': 0.004, 'mouthPressLeft': 0.011, 'mouthPressRight': 0.017,
                 'jawOpen': 0.03}                                                          # t8287.0
# REJECTED 2026-09-29 as slop: the crowbar pick - lips pressed, blank, face turned.
CROWBAR_BLANK = {'_lipGap': 0.006, '_turned': 0.577, 'browDownLeft': 0.047, 'browDownRight': 0.028,
                 'browInnerUp': 0.037, 'eyeBlinkLeft': 0.209, 'eyeBlinkRight': 0.067, 'eyeLookOutLeft': 0.083,
                 'eyeLookOutRight': 0.109, 'mouthPressLeft': 0.233, 'mouthPressRight': 0.048,
                 'mouthStretchRight': 0.376, 'mouthRollLower': 0.009, 'jawOpen': 0.001}    # t5629
# Other negatives: turned to profile while talking; eyes cast screen-right.
CROWBAR_PROFILE = {'_lipGap': 0.085, '_turned': 1.0, 'browDownLeft': 0.266, 'browDownRight': 0.004,
                   'eyeBlinkLeft': 0.361, 'eyeBlinkRight': 0.03, 'eyeLookOutLeft': 0.665,
                   'mouthPressLeft': 0.013, 'mouthPressRight': 0.028}                      # t5708.5
MOORE_GLANCE_AWAY = {'_lipGap': 0.035, '_turned': 1.0, 'browDownLeft': 0.016, 'browDownRight': 0.022,
                     'eyeBlinkLeft': 0.121, 'eyeBlinkRight': 0.006, 'eyeLookOutLeft': 0.032,
                     'eyeLookOutRight': 0.381, 'mouthPressLeft': 0.023}                    # t7926
CROWBAR_TALKING = {'_lipGap': 0.079, '_turned': 0.033, 'browDownLeft': 0.043, 'browDownRight': 0.049,
                   'eyeBlinkLeft': 0.107, 'eyeBlinkRight': 0.073, 'eyeLookOutLeft': 0.404,
                   'eyeLookOutRight': 0.005, 'mouthPressLeft': 0.012, 'mouthPressRight': 0.005,
                   'jawOpen': 0.273}                                                        # t5667.0
# Defendant, same crowbar window: the 'nervous' pick (pressed lips, staring off)
# and the worried face 19 s earlier (inner brows up, talking to the camera).
DEF_BLANK = {'_lipGap': 0.003, 'browDownLeft': 0.047, 'browDownRight': 0.017, 'browInnerUp': 0.042,
             'eyeBlinkLeft': 0.106, 'eyeBlinkRight': 0.053, 'eyeLookOutLeft': 0.161, 'mouthPressLeft': 0.728,
             'mouthPressRight': 0.29, 'mouthStretchLeft': 0.017, 'mouthStretchRight': 0.03,
             'mouthRollLower': 0.395}                                                       # t5645
DEF_WORRIED = {'_lipGap': 0.032, 'browDownLeft': 0.004, 'browDownRight': 0.001, 'browInnerUp': 0.373,
               'eyeBlinkLeft': 0.137, 'eyeBlinkRight': 0.034, 'eyeLookOutRight': 0.115,
               'mouthPressLeft': 0.024, 'mouthPressRight': 0.008, 'mouthStretchLeft': 0.024,
               'mouthStretchRight': 0.042}                                                  # t5626.5


def _real_expression():
    sys.path.insert(0, str(thumbnail.ROOT / "tools"))
    import importlib
    import expression
    return importlib.reload(expression)


def test_boyd_look_ranks_the_approved_moore_faces_over_the_rejected_blank_stare():
    E = _real_expression()
    assert E.boyd_look(CROWBAR_BLANK) == 0.0                    # pressed lips, no speech, turned
    for approved in (MOORE_SENTENCE, MOORE_HOOK, MOORE_MIDWORD):
        assert E.boyd_look(approved) > 0.3                      # hearing p90: Moore 0.33, crowbar 0.42
    assert E.boyd_look(MOORE_MIDWORD) > 0.8
    assert E.boyd_look(CROWBAR_TALKING) > 0.8


def test_boyd_look_refuses_profile_blink_and_eyes_away_from_the_defendant():
    E = _real_expression()
    assert E.boyd_look(CROWBAR_PROFILE) == 0.0                  # talking, but turned to profile
    facing = {**MOORE_GLANCE_AWAY, "_turned": 0.0}
    assert E.boyd_look(facing) == 0.0                           # eyes screen-right, away from his tile
    assert E.boyd_look(facing, "eyeLookOutLeft") > 0.0          # Boyd's tile on the left: toward him
    assert E.boyd_look({**MOORE_MIDWORD, "eyeBlinkLeft": 0.6, "eyeBlinkRight": 0.6}) == 0.0
    # pressing the lips shut on an otherwise identical face costs it the pick
    assert E.boyd_look({**MOORE_MIDWORD, "mouthPressLeft": 0.23, "mouthPressRight": 0.05}) \
        < 0.5 * E.boyd_look(MOORE_MIDWORD)


def test_nervous_defendant_is_worried_brows_not_pressed_lips():
    E = _real_expression()
    assert E.score(DEF_WORRIED, "nervous") > 0.1
    assert E.score(DEF_BLANK, "nervous") < 0.05
    assert E.score(DEF_WORRIED, "nervous") > 3 * E.score(DEF_BLANK, "nervous")
