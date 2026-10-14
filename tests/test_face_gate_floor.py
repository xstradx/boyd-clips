"""face_gate's blur floor: crisp thumbnails that were held on 2026-10-01 pass, a soft reject still fails.

Fixtures are real generated thumbnails (out/review/repack_eWsve0icYUk_2284_package B.try3 / C.try3 and the soft
sneaker B made with the v1 brief). The vision critic is not called here.
"""
from pathlib import Path
import importlib

import pytest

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


def test_disabled_face_review_never_turns_sharpness_into_likeness(monkeypatch):
    from boydclips import llm
    real = importlib.reload(fg)  # bypass the suite's fake face pass for this policy control
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    class Forbidden:
        def complete(self, *args, **kwargs):
            pytest.fail("disabled face review reached model transport")
    monkeypatch.setattr(real, "face_sharpness", lambda image: [500])
    result = real.check(FIX / "profile_face_crisp.jpg", [], backend=Forbidden())
    assert result["ok"] is None and result["same_person"] is None and result["natural"] is None
    assert result["sharpness_measurement"] == {"status": "measured", "ok": True, "reason": ""}
    assert result["status"] == "manual_review_required"
    monkeypatch.setattr(real, "face_sharpness", lambda image: [25])
    result = real.check(FIX / "soft_face_reject.jpg", [], backend=Forbidden())
    assert result["ok"] is None and result["sharpness_measurement"]["ok"] is False


def test_disabled_face_review_reports_absent_measurements_and_detector_failure(monkeypatch):
    from boydclips import llm
    real = importlib.reload(fg)
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(real, "face_sharpness", lambda image: [])
    result = real.check(FIX / "profile_face_crisp.jpg", [])
    assert result["sharpness_measurement"]["status"] == "not_measured"
    assert result["sharpness_measurement"]["ok"] is None
    def failed(image):
        raise RuntimeError("local detector unavailable")
    monkeypatch.setattr(real, "face_sharpness", failed)
    result = real.check(FIX / "profile_face_crisp.jpg", [])
    assert result["sharpness_measurement"]["status"] == "unavailable"
    assert result["ok"] is None and "detector unavailable" in result["sharpness_measurement"]["reason"]
    result = real.check(FIX / "missing.jpg", [FIX / "missing-source.jpg"])
    assert result["sharpness_measurement"]["status"] == "unavailable"
    assert result["source_validation"]["missing_files"]
