"""face_gate's blur floor: crisp thumbnails that were held on 2026-10-01 pass, a soft reject still fails.

Fixtures are real generated thumbnails (out/review/repack_eWsve0icYUk_2284_package B.try3 / C.try3 and the soft
sneaker B made with the v1 brief). The vision critic is not called here.
"""
from pathlib import Path

from boydclips import face_gate as fg

FIX = Path(__file__).parent / "fixtures" / "face_gate"


def _blurry(name: str) -> list[int]:
    return [s for s in fg.face_sharpness(FIX / name) if s < fg.MIN_FACE_SHARPNESS]


def test_greyscale_background_face_is_not_a_main_face():
    # The hero hides his face behind cuffed hands; the only faces found are the grey, deliberately blurred
    # background (measured 2 and 1 before the saturation rule).
    assert fg.face_sharpness(FIX / "grey_background_hands_over_face.jpg") == []


def test_turned_face_is_not_measured():
    # The right panel's defendant looks down in profile: crisp, but measured 7 before the eye-span rule.
    assert _blurry("profile_face_crisp.jpg") == []


def test_soft_face_still_fails():
    assert _blurry("soft_face_reject.jpg")
