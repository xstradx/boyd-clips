# -*- coding: utf-8 -*-
"""image_gen: the Codex image session and the measurements cover_gen's QC reads.

Moved from tests/test_thumb_direct.py (archived 2026-09-29 with the direct_gen
A/B/C route); these cover the pieces the kept routes still use.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from boydclips import image_gen as IG

ROOT = Path(__file__).resolve().parents[1]
FONT = ROOT / "assets" / "fonts" / "Anton-Regular.ttf"
CFG = {"text_margin_frac": 0.02, "identity_min": 0.55}


def _synthetic(path: Path, size=(1672, 941), text="MY PHONE GOT STOLEN.", text_y=0.78, margin_ok=True, seed=0):
    """A stand-in for a generated thumbnail: dark room, warm blob subject,
    one bold caps line. No real faces."""
    rng = np.random.default_rng(seed)
    w, h = size
    arr = rng.integers(30, 90, (h, w, 3), dtype=np.uint8)
    im = Image.fromarray(arr, "RGB")
    d = ImageDraw.Draw(im)
    d.ellipse((w * 0.1, h * 0.15, w * 0.45, h * 0.9), fill=(210, 160, 120))
    font = ImageFont.truetype(str(FONT), int(h * 0.14)) if FONT.exists() else ImageFont.load_default()
    if text:
        tw = d.textbbox((0, 0), text, font=font)[2]
        x = (w - tw) // 2 if margin_ok else -8
        d.text((x, int(h * text_y)), text, font=font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
    im.save(path)
    return path


def test_text_geometry_flags_margin_and_size(tmp_path):
    import cv2
    ok = _synthetic(tmp_path / "ok.png")
    g = IG.text_geometry(cv2.imread(str(ok)), CFG)
    assert g["found"] and not g["touches_margin"] and g["height_frac"] >= 0.09
    edge = _synthetic(tmp_path / "edge.png", margin_ok=False)
    g2 = IG.text_geometry(cv2.imread(str(edge)), CFG)
    assert g2["found"] and g2["touches_margin"]


def test_text_face_collision_uses_clusters_without_filling_blank_space():
    face = [{"box": [20, 20, 100, 100]}]
    spaced = {"bbox": [0, 0, 200, 200], "boxes": [[0, 0, 20, 20], [130, 130, 200, 200]]}
    assert IG.text_face_overlap(spaced, face) == 0
    actual_collision = {**spaced, "boxes": spaced['boxes'] + [[20, 20, 120, 70]]}
    assert IG.text_face_overlap(actual_collision, face) == .5


def test_ocr_joined_words_preserve_all_letters_and_negations():
    want = ['it', 'still', "wasn't", 'yours']
    assert IG.recovered_copy_words(want, ["ITSTILLWASN'TYOURS"]) == {0, 1, 2, 3}
    assert IG.recovered_copy_words(want, ['IT', 'STILL', 'WAS', 'YOURS']) == {0, 1, 3}
    assert IG.recovered_copy_words(['not', 'your', 'building'], ['YOURBUILDING']) == {1, 2}
    assert IG.recovered_copy_words(['20', 'dollars'], ['200DOLLARS']) == set()
    assert IG.recovered_copy_words(['he', 'stole'], ['SHE', 'STOLE']) == {1}
    assert IG.recovered_copy_words(['20', 'dispute'], ['S20 DISPUTE'], ('20',)) == {0, 1}
    assert IG.recovered_copy_words(['20', 'dispute'], ['S200 DISPUTE'], ('20',)) == {1}
    assert IG.recovered_copy_words(['20', 'dispute'], ['S20 DISPUTE']) == {1}


def test_ocr_digit_lookalikes_count_only_where_a_digit_is_expected():
    want = ['90', 'days', 'in', 'custody']
    # crowbar B, 2026-09-28: RapidOCR read "9O DAYS IN CUSTODY" and QC called the 90 missing
    assert IG.recovered_copy_words(want, ['9O DAYS IN CUSTODY']) == {0, 1, 2, 3}
    assert IG.recovered_copy_words(want, ['9ODAYS']) == {0, 1}
    assert IG.recovered_copy_words(['10', 'days'], ['|0 DAYS']) == {0, 1}
    assert IG.recovered_copy_words(['10', 'days'], ['lO DAYS']) == {0, 1}
    # a different or truncated number still fails
    assert IG.recovered_copy_words(want, ['9 DAYS IN CUSTODY']) == {1, 2, 3}
    assert IG.recovered_copy_words(want, ['80 DAYS']) == {1}
    assert IG.recovered_copy_words(want, ['SO DAYS']) == {1}
    # letters are never read as digits where a letter is expected
    assert IG.recovered_copy_words(['so', 'easy'], ['50 EASY']) == {1}
    assert IG.recovered_copy_words(['why', 'are'], ['WHY | ARE']) == {0, 1}


def test_norm_tokens_strip_punctuation_and_curly_quotes():
    assert IG._norm_tokens("\u201cWHY?\u201d  8 MONTHS.") == ["why", "8", "months"]


def test_identity_gate_on_a_real_generated_thumbnail():
    """The probe from 2026-09-06: generated faces vs the Flores source crops."""
    import cv2
    probe = ROOT / "out" / "review" / "bridge_probe_2026-09-06" / "probe1.png"
    refs = {"defendant": Path(r"D:/Boyd Clips/thumbwork/FLORES/defendant_surgical.png"),
            "boyd": Path(r"D:/Boyd Clips/thumbwork/FLORES/judge_surgical.png")}
    if not probe.exists() or not all(p.exists() for p in refs.values()):
        pytest.skip("probe or Flores assets missing")
    fi = IG.faces_and_identity(cv2.imread(str(probe)), refs, CFG)
    by = {f["match"]: f["cosine"] for f in fi["faces"] if f["match"]}
    assert by.get("defendant", 0) >= CFG["identity_min"] and by.get("boyd", 0) >= CFG["identity_min"]
    assert all(not f["cut_by_frame"] for f in fi["faces"])


def test_usage_limit_is_reported_as_such(tmp_path, monkeypatch):
    """A refused session must surface the platform's reason and retry time,
    not a generic 'no output' error."""
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)  # mocked legacy transport control only
    log_text = ("prompt echoed..." + chr(10) + "ERROR: You've hit your usage limit. Upgrade to Pro, "
                "visit usage or try again at 7:48 PM." + chr(10))

    def fake_run(cmd, **kw):
        kw["stdout"].write(log_text)
        return subprocess.CompletedProcess(cmd, 1)
    monkeypatch.setattr(IG.subprocess, "run", fake_run)
    monkeypatch.setattr(IG.shutil, "which", lambda name: "codex.cmd")
    _synthetic(tmp_path / "d.png", (300, 300), text="")
    with pytest.raises(IG.UsageLimit) as ei:
        IG.run_codex("p", [("defendant_1", tmp_path / "d.png")], tmp_path / "w", {}, schema=tmp_path / "s.json")
    assert "7:48 PM" in str(ei.value)


def test_run_codex_passes_the_schema_and_attachments(tmp_path, monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)  # mocked legacy transport control only
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        (tmp_path / "w" / "last_message.json").write_text('{"file": "x.png"}', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(IG.subprocess, "run", fake_run)
    monkeypatch.setattr(IG.shutil, "which", lambda name: "codex.cmd")
    _synthetic(tmp_path / "d.png", (300, 300), text="")
    data = IG.run_codex("p", [("frame", tmp_path / "d.png")], tmp_path / "w", {"model": "m1"},
                        schema=tmp_path / "s.json")
    cmd = seen["cmd"]
    assert data["file"] == "x.png"
    assert cmd[cmd.index("--output-schema") + 1] == str(tmp_path / "s.json")
    assert cmd[cmd.index("-m") + 1] == "m1" and str(tmp_path / "w" / "frame.png") in cmd


@pytest.mark.parametrize("attachments", [[], [("missing", Path("missing-reference.png"))]])
def test_disabled_codex_generation_stops_before_staging_or_transport(tmp_path, monkeypatch, attachments):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm, "thumbnail_generation_enabled", lambda: False)
    def forbidden(*args, **kwargs):
        pytest.fail("disabled outer image model reached staging or transport")
    monkeypatch.setattr(IG, "_stage_image", forbidden)
    monkeypatch.setattr(IG.subprocess, "run", forbidden)
    with pytest.raises(llm.ModelVisionDisabledError, match="outer Codex image interpretation is disabled"):
        IG.run_codex("generation requested", attachments, tmp_path / "work", {}, tmp_path / "schema.json")
    assert not (tmp_path / "work").exists()


def test_thumbnail_generation_exception_opens_only_the_generation_route(monkeypatch):
    # Nathan 2026-10-14: Codex may get real frames to GENERATE a thumbnail while
    # model vision for review stays off. The route blocker follows that flag.
    from boydclips import llm

    class Reads:
        uses_model_vision = True

    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm, "thumbnail_generation_enabled", lambda: True)
    assert IG.generation_route_blocker(Reads()) is None
    monkeypatch.setattr(llm, "thumbnail_generation_enabled", lambda: False)
    assert "Generation route pending" in IG.generation_route_blocker(Reads())


def test_production_policy_allows_thumbnail_generation_but_not_model_review():
    from boydclips import llm
    assert llm.model_vision_enabled() is False
    assert llm.thumbnail_generation_enabled() is True
