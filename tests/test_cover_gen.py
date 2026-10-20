"""The Short cover generated from a real frame (cover_gen), behind a spend gate.

Nathan, 2026-09-28: the Short cover puts the defendant on top, Judge Boyd on the
bottom, no arrow. Every cover he loved was image-model generation from a real
hearing frame plus style references (the Moore recipe). 2026-09-29: the long-form
A/B/C are no longer planned here - tools/package_case.py is the only long-form
method ("kill the older version your version is it"); the old landscape A/B/C
tests are in archive/2026-09-29-old-packaging/tests/. These tests pin:

* the case run stops at "generation pending" and never calls a runner;
* the plan is the cover alone; an old landscape step is refused;
* pending is NOT a candidate-readiness failure, but approval/publish refuse it;
* the cover text is 1-5 words and is checked before any frame is touched;
* a FakeRunner run writes a complete receipt and a delivery-size file;
* publish needs Nathan's review, bound to the exact bytes;
* small faces are never upscaled in the frame prep;
* the Codex runner uses its own model key, not the Claude brain, and still
  runs the landscape jobs tools/package_case.py sends it.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from boydclips import cover_gen, image_gen, locked_packaging as locked, pipeline, readiness, thumbnail
from boydclips.config import load_config

TEXT = "Why did you never report? I revoke your probation. I sentence you to eight months in state jail."
FIELDS = {"violation": "never reporting", "outcome": "eight months", "hook_line": "Why did you never report?"}
BRAIN = {"A": "Man Who Never Reported to Probation Gets Grilled by Judge Boyd",
         "B": "He Never Reported, So Judge Boyd Revoked Him for EIGHT MONTHS",
         "C": "Probationer Who Skipped Every Check-In Makes Judge Boyd SNAP",
         "B_thumb": "8 months in jail", "C_banner": "never reported"}
SMALL_FACE = (210.0, 160.0, 72.0, 80.0)      # the 63-83 px faces the compositor blew up 4-6x


def qc_ok(step, final, ctx, s):
    return {"ok": True, "gates": [{"gate": "stub", "ok": True, "detail": "test"}]}


def qc_flags(step, final, ctx, s):
    return {"ok": False, "gates": [{"gate": "identity_boyd", "ok": False, "detail": "test flag"}]}


@pytest.fixture(autouse=True)
def legacy_fake_face_review_control(monkeypatch):
    """Legacy fake-review tests opt in locally; disabled-policy controls override this."""
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)


@pytest.fixture
def frames(tmp_path, monkeypatch):
    """A 1280x720 two-tile Zoom frame; the real frame prep runs on it with the
    measuring helpers stubbed (no models needed)."""
    frame = tmp_path / "frame.png"
    image = Image.new("RGB", (1280, 720), (40, 120, 60))
    image.paste(Image.new("RGB", (640, 720), (40, 60, 140)), (640, 0))
    ImageDraw.Draw(image).rectangle((210, 160, 282, 240), fill=(190, 150, 120))
    image.save(frame)
    monkeypatch.setattr(thumbnail, "_sharpest_frame", lambda *a: frame)
    monkeypatch.setattr(thumbnail.render, "detect_tile_crops",
                        lambda *a: ("crop=640:720:0:0", "crop=640:720:640:0"))
    monkeypatch.setattr(thumbnail, "_judge_tile_side", lambda *a: ("right", "fixture identity"))
    monkeypatch.setattr(thumbnail, "subject_face", lambda *a: SMALL_FACE)
    monkeypatch.setattr(thumbnail, "choose_frame", lambda candidates, *a: candidates[0])
    return frame


def tcfg():
    return dict(load_config().get("packaging.thumbnail", {}) or {})


def settings():
    return cover_gen.settings(tcfg())


def make_pkg(titles=BRAIN):
    return pipeline._short_copy_only(locked.build(FIELDS, TEXT, titles=titles))


def _bare_pipe():
    pipe = object.__new__(pipeline.Pipeline)
    config = {"packaging.thumbnail": tcfg()}
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: config.get(key, default))
    return pipe


def make_bundle(tmp_path: Path) -> Path:
    """A review folder whose Short cover is prepared (PENDING) and bound, as the
    case run leaves it. The frames fixture must be active."""
    review = tmp_path / "review"
    review.mkdir(exist_ok=True)
    (tmp_path / "source.mp4").write_bytes(b"source fixture; frames are stubbed")
    short = review / "short.mp4"
    short.write_bytes(b"fixture short")
    result = {"short": {"clip_id": "video:10:short", "file_path": str(short)}}
    _bare_pipe()._default_short_cover(tmp_path / "source.mp4", 0.0, {"start_s": 10.0, "hook_start_s": 20.0},
                                      review, make_pkg(), result)
    manifest = review / "manifest.json"
    manifest.write_text(json.dumps({"outputs": {"short": result["short"]}}), encoding="utf-8")
    return manifest


@pytest.fixture
def no_spend(monkeypatch):
    """Any runner call during the daily/case run is a spend-gate breach."""
    def boom(*a, **k):
        raise AssertionError("a runner was called without an approval")
    monkeypatch.setattr(cover_gen.CodexRunner, "generate", boom)
    monkeypatch.setattr(cover_gen.FakeRunner, "generate", boom)


# ---------------------------------------------------------------- spend gate


def test_case_run_prepares_a_pending_cover_and_calls_no_runner(tmp_path, frames, no_spend):
    manifest = make_bundle(tmp_path)
    review = manifest.parent
    short = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]
    cover = short["vertical_thumbnail"]
    assert short["vertical_thumbnail_required"] is True
    assert cover["generation_status"] == cover_gen.PENDING and cover["file_path"] is None
    thumbs = review / "thumbs"
    record = json.loads((thumbs / "PENDING.json").read_text(encoding="utf-8"))
    assert [row["step"] for row in record["plan"]] == ["cover"]          # no long-form A/B/C here
    assert record["estimated_images"] == 1 and "--approve" in record["approve_command"]
    row = record["plan"][0]
    assert cover_gen._text_sha((thumbs / row["prompt_file"]).read_text(encoding="utf-8")) == row["prompt_sha256"]
    assert all(cover_gen.sha256(Path(item["path"])) == item["sha256"] for item in row["inputs"])
    note = (thumbs / "PENDING.md").read_text(encoding="utf-8")
    assert note.startswith("# SHORT COVER - GENERATION PENDING") and "package_case" in note
    assert "A_base" not in note and "OLD PACKAGING" not in note
    assert not (thumbs / "native").exists() and not (thumbs / "receipts").exists()
    assert not list(review.glob("*.jpg"))
    readiness._require_vertical_short_thumbnail(short)                 # pending is not a failure
    with pytest.raises(readiness.ReadinessError, match="pending generation"):
        readiness._require_cover_review(short)


def test_short_only_cover_is_pending_then_generated_and_reviewed(tmp_path, frames):
    review = tmp_path / "review"
    review.mkdir()
    short = review / "short.mp4"
    short.write_bytes(b"short-only fixture")
    pkg = {"short_cover_text": "EIGHT MONTHS", "hook_line": "Why did you never report?"}
    cover = _bare_pipe()._short_only_cover(tmp_path / "source.mp4", 0.0, {"start_s": 10, "hook_start_s": 20},
                                           review, pkg, short)
    assert cover["generation_status"] == cover_gen.PENDING and cover["file_path"] is None
    record = json.loads((review / "thumbs" / "PENDING.json").read_text(encoding="utf-8"))
    assert [row["step"] for row in record["plan"]] == ["cover"]
    manifest = review / "manifest.json"
    manifest.write_text(json.dumps({"workflow": "short_only", "outputs": {
        "short": {"file_path": str(short), "vertical_thumbnail_required": True, "vertical_thumbnail": cover},
        "short_cover": cover}}), encoding="utf-8")
    runner = cover_gen.FakeRunner()
    summary = cover_gen.approve_and_generate(manifest, runner, max_images=1, qc=qc_ok, s=settings())
    assert summary["steps"] == ["cover"] and len(runner.calls) == 1
    data = json.loads(manifest.read_text(encoding="utf-8"))
    readiness._require_vertical_short_thumbnail(data["outputs"]["short"])
    with pytest.raises(readiness.ReadinessError, match="visual review"):
        readiness._require_cover_review(data["outputs"]["short"])
    cover_gen.record_review(manifest)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    readiness._require_cover_review(data["outputs"]["short"])
    with Image.open(data["outputs"]["short"]["vertical_thumbnail"]["file_path"]) as im:
        assert im.size == (1080, 1920)


def test_approval_budget_is_enforced_before_any_call(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    runner = cover_gen.FakeRunner()
    with pytest.raises(cover_gen.CoverGenError, match="covers 0 image"):
        cover_gen.approve_and_generate(manifest, runner, max_images=0, qc=qc_ok, s=settings())
    assert runner.calls == []
    # the cover + up to 2 remakes when face_gate finds an unnatural face (2026-10-01)
    assert settings()["max_images_per_approval"] == 3


def test_old_landscape_steps_are_refused(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    thumbs = manifest.parent / "thumbs"
    with pytest.raises(cover_gen.CoverGenError, match="only step"):
        cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, only=["A"],
                                       qc=qc_ok, s=settings())
    record = json.loads((thumbs / "PENDING.json").read_text(encoding="utf-8"))
    old = json.loads(json.dumps(record))
    old["plan"].insert(0, {**record["plan"][0], "step": "A_base", "orientation": "landscape"})
    (thumbs / "PENDING.json").write_text(json.dumps(old), encoding="utf-8")
    with pytest.raises(cover_gen.CoverGenError, match="retired 2026-09-29"):
        cover_gen.check_pending(thumbs / "PENDING.json")
    arrow = json.loads(json.dumps(record))
    arrow["plan"][0]["arrow"] = True
    (thumbs / "PENDING.json").write_text(json.dumps(arrow), encoding="utf-8")
    with pytest.raises(cover_gen.CoverGenError, match="no arrow"):
        cover_gen.check_pending(thumbs / "PENDING.json")
    (thumbs / "PENDING.json").write_text(json.dumps(record), encoding="utf-8")
    cover_gen.check_pending(thumbs / "PENDING.json")                      # positive control


def test_pending_cover_that_changed_or_lost_an_input_is_a_readiness_failure(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    short = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]
    thumbs = manifest.parent / "thumbs"
    prompt = thumbs / "prompts" / "cover.txt"
    original = prompt.read_text(encoding="utf-8")
    prompt.write_text(original + " Add an arrow.", encoding="utf-8")
    with pytest.raises(readiness.ReadinessError, match="prompt for cover changed"):
        readiness._require_vertical_short_thumbnail(short)
    prompt.write_text(original, encoding="utf-8")
    readiness._require_vertical_short_thumbnail(short)                  # positive control
    (thumbs / "inputs" / "identity_defendant.png").unlink()
    with pytest.raises(readiness.ReadinessError, match="identity_defendant is missing"):
        readiness._require_vertical_short_thumbnail(short)


def test_a_cover_from_the_retired_routes_is_refused(tmp_path):
    short = tmp_path / "short.mp4"
    short.write_bytes(b"fixture")
    old = {"file_path": str(short), "vertical_thumbnail_required": True,
           "vertical_thumbnail": {"layout": "moore_large_faces_white_red_v1", "file_path": str(short)}}
    with pytest.raises(readiness.ReadinessError, match="old A/B/C packaging route"):
        readiness._require_vertical_short_thumbnail(old)
    with pytest.raises(readiness.ReadinessError, match="old A/B/C packaging route"):
        readiness._require_cover_review(old)


def test_fake_runner_end_to_end_writes_the_receipt_and_needs_the_review(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    runner = cover_gen.FakeRunner()
    summary = cover_gen.approve_and_generate(manifest, runner, max_images=1, qc=qc_ok, s=settings())
    assert summary["steps"] == ["cover"]
    assert summary["images_generated_total"] == 1 and summary["model_calls_used"] == 1
    review = manifest.parent
    rec = json.loads((review / "thumbs" / "receipts" / "cover.json").read_text(encoding="utf-8"))
    assert rec["receipt_type"] == cover_gen.RECEIPT_TYPE and rec["model"] == "fake-image-model"
    assert rec["prompt"] and cover_gen._text_sha(rec["prompt"]) == rec["prompt_sha256"]
    assert rec["native"]["sha256"] == cover_gen.sha256(Path(rec["native"]["path"]))
    assert tuple(rec["native"]["size"]) == (941, 1672)
    assert rec["source_frame"]["sha256"] and all(ref["sha256"] for ref in rec["style_refs"])
    with Image.open(review / "short_cover.jpg") as im:
        assert im.size == (1080, 1920)                     # resized from the model's native size
    assert not (review / "A.jpg").exists()
    short = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]
    assert short["vertical_thumbnail"]["generation_status"] == cover_gen.GENERATED
    readiness._require_vertical_short_thumbnail(short)
    with pytest.raises(readiness.ReadinessError, match="visual review"):
        readiness._require_cover_review(short)
    cover_gen.record_review(manifest)
    short = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]
    readiness._require_cover_review(short)
    # Negative control: the cover touched after the review is refused.
    with Image.open(review / "short_cover.jpg") as im:
        im.convert("RGB").transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(review / "short_cover.jpg", quality=95)
    with pytest.raises(readiness.ReadinessError):
        readiness._require_cover_review(short)


def test_generated_cover_needs_9x16_and_its_receipt(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, qc=qc_ok, s=settings())
    short = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]
    vertical = short["vertical_thumbnail"]
    assert vertical["layout"] == cover_gen.COVER_LAYOUT and vertical["arrow"] is False
    readiness._require_vertical_short_thumbnail(short)
    Image.new("RGB", (1920, 1080)).save(vertical["file_path"])      # replaced by a landscape image
    with pytest.raises(readiness.ReadinessError, match="not the file its generation receipt recorded"):
        readiness._require_vertical_short_thumbnail(short)


# ---------------------------------------------------------------- cover text and prompt


def test_cover_text_is_b_thumb_and_at_most_five_words_before_any_frame(tmp_path, monkeypatch):
    assert make_pkg()["short_cover_text"] == "8 MONTHS IN JAIL"          # brain-written B_thumb
    assert locked.build(FIELDS, TEXT)["short_cover_text"] == "EIGHT MONTHS"   # no brain copy: the duration
    assert cover_gen.require_cover_text("four years") == "FOUR YEARS"
    for bad in ("", "ONE TWO THREE FOUR FIVE SIX"):
        with pytest.raises(cover_gen.CoverGenError, match="1-5 words"):
            cover_gen.require_cover_text(bad)
    monkeypatch.setattr(thumbnail, "prepare_packaging_frames",
                        lambda *a, **k: pytest.fail("frames extracted before the cover text was checked"))
    long_pkg = dict(make_pkg(), short_cover_text="HE GOT EIGHT MONTHS IN THE JAIL")
    with pytest.raises(cover_gen.CoverGenError, match="1-5 words"):
        cover_gen.prepare(tmp_path / "s.mp4", 0.0, {"hook_start_s": 1}, long_pkg, tmp_path, tcfg())


def test_a_weak_click_score_flags_the_cover_but_never_holds_it(tmp_path, frames):
    """spec/SPEC.md section 5: an AI score is advice. The click check used to BLOCK the
    Short cover (63 of 82 pending covers were held). The score is now recorded on the
    step and the cover still goes to Nathan's approval."""
    (tmp_path / "source.mp4").write_bytes(b"source fixture; frames are stubbed")
    pkg = make_pkg()
    pkg["click_check"] = {"scores": {"cover": {"score": 3, "reason": "vague"}},
                          "min_required": 7, "weak": ["cover"]}
    out = cover_gen.prepare(tmp_path / "source.mp4", 0.0, {"start_s": 10.0, "hook_start_s": 20.0},
                            pkg, tmp_path, tcfg())
    record = out["record"]
    row = record["plan"][0]
    assert not row.get("blocked") and "click check 3" in row["advisory"]
    assert record["estimated_images"] == 1 and "blocked" not in record
    assert cover_gen._plan_order(record, None) == ["cover"]
    assert cover_gen._plan_order(record, ["cover"]) == ["cover"]          # --approve on it is allowed
    old = json.loads(json.dumps(record))                                   # a PENDING.json written before this fix
    old["plan"][0]["blocked"] = "click check 3: vague"
    assert cover_gen._plan_order(old, ["cover"]) == ["cover"]
    note = tmp_path / cover_gen.THUMBS / "PENDING.md"
    assert "ADVISORY" in note.read_text(encoding="utf-8") and "BLOCKED" not in note.read_text(encoding="utf-8")


def test_cover_lines_follow_the_moore_split():
    assert cover_gen.cover_lines("REPORTING IS SO EASY") == (["REPORTING", "IS SO EASY"], ["SO", "EASY"])
    assert cover_gen.cover_lines("FOUR YEARS")[0] == ["FOUR", "YEARS"]
    assert cover_gen.cover_lines("REVOKED") == (["REVOKED"], ["REVOKED"])


def _prompt_inputs():
    return [{"role": "source_frame"}, {"role": "style_ref"}, {"role": "identity_defendant"},
            {"role": "identity_boyd"}]


def test_cover_prompt_puts_the_defendant_on_top_with_the_searched_look_and_no_arrow():
    copy = cover_gen.package_copy(make_pkg())
    looked = {"defendant_side": "left", "expression": {"defendant_profile": "nervous"}}
    prompt = cover_gen.prompt_cover(copy, _prompt_inputs(), looked, settings())
    assert "No arrow anywhere on the cover" in prompt
    assert "defendant in a tight recognizable photographic head-and-shoulders crop in the TOP half" in prompt
    assert "Judge Stephanie Boyd, in her black robe, in the BOTTOM half" in prompt
    assert "glasses" not in prompt                  # Moore's glasses; this hearing had none
    assert "never a style reference" in prompt and "ONLY from input 1" in prompt
    assert "mid-sentence facing the camera" in prompt and "looking nervous" in prompt
    assert "never softened to neutral" in prompt
    # the prompt may only forbid inventing: furniture, audience evidence, and (editorial_direction.md) dialogue
    assert "invent" not in (prompt.lower().replace("invented furniture", "").replace("invent audience evidence", "")
                            .replace("invented courtroom dialogue", ""))
    unsearched = cover_gen.prompt_cover(copy, _prompt_inputs(), {"defendant_side": "left"}, settings())
    assert "mid-sentence" not in unsearched and "Keep them exactly" in unsearched


# ---------------------------------------------------------------- frames, review, runner


def test_small_faces_are_never_upscaled(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    record = json.loads((manifest.parent / "thumbs" / "PENDING.json").read_text(encoding="utf-8"))
    src = record["frames"]["source_frame"]
    assert src["sha256"] == cover_gen.sha256(frames)             # the hearing frame, byte for byte
    assert record["frames"]["upscaled"] is False
    for role in ("identity_defendant", "identity_boyd"):
        crop = record["frames"][role]
        x0, y0, x1, y1 = crop["box_in_tile"]
        assert crop["size"] == [x1 - x0, y1 - y0] and crop["resized"] is False
        assert crop["face_px"] == [72, 80]
        with Image.open(crop["path"]) as im:
            assert list(im.size) == crop["size"]


def test_review_requires_accepting_flagged_qc_and_binds_bytes(tmp_path, frames):
    manifest = make_bundle(tmp_path)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, qc=qc_flags, s=settings())
    with pytest.raises(cover_gen.CoverGenError, match="accept-qc-failures"):
        cover_gen.record_review(manifest)
    review = cover_gen.record_review(manifest, accept_qc_failures=True)
    assert set(review["items"]) == {"cover"}
    assert review["qc_failures_accepted"]
    vertical = json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["short"]["vertical_thumbnail"]
    current = {"cover": vertical["file_path"]}
    cover_gen.verify_review(vertical["visual_review"], current)
    Image.new("RGB", (1080, 1920), "red").save(current["cover"])
    with pytest.raises(cover_gen.CoverGenError, match="changed after its visual review"):
        cover_gen.verify_review(vertical["visual_review"], current)


def test_codex_runner_uses_its_own_model_key_and_runs_package_case_jobs(tmp_path, monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)  # fake run_codex, never a live transport
    """tools/package_case.py sends landscape A/B/C jobs straight to this runner."""
    s = settings()
    brain = str(load_config().require("analysis.model"))
    assert s["codex_model"] != brain            # the Claude brain; codex would reject it
    seen = {}

    def fake_run_codex(prompt, attachments, workdir, cfg, schema, extra_args=None):
        seen.update(prompt=prompt, attachments=attachments, cfg=cfg, schema=schema)
        Image.new("RGB", (1672, 941)).save(workdir / "A.png")
        return {"file": "A.png", "images_generated_total": 1, "notes": "ok", "_log": "log"}

    monkeypatch.setattr(image_gen, "run_codex", fake_run_codex)
    frame = tmp_path / "frame.png"
    Image.new("RGB", (1920, 1080)).save(frame)
    job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief="BRIEF TEXT",
                        text="WHY?", inputs=[("source_frame", frame)], out_name="A.png")
    result = cover_gen.make_runner(s).generate(job, tmp_path / "work")
    assert seen["cfg"]["model"] == s["codex_model"] and seen["cfg"]["model"] != brain
    assert seen["cfg"]["stage_max_side"] >= 1920          # the 1920x1080 frame is staged whole
    assert json.loads(Path(seen["schema"]).read_text(encoding="utf-8")) == cover_gen.GEN_SCHEMA
    assert seen["attachments"] == [("input_1_source_frame", frame)]
    assert "exactly ONCE" in seen["prompt"] and "BRIEF TEXT" in seen["prompt"]
    assert result["images_generated_total"] == 1 and Path(result["file"]).is_file()
    out = cover_gen.normalize(Path(result["file"]), tmp_path / "A.jpg", cover_gen.LANDSCAPE)
    assert out["size"] == [1280, 720]


def test_codex_runner_prompt_matches_the_style_note():
    job = cover_gen.Job(step="cover", kind="composite", orientation="portrait", brief="B",
                        text="WHY?", inputs=[], out_name="cover.png")
    prompt = cover_gen.CodexRunner(settings()).prompt(job)
    assert "do not add, drop or reword" not in prompt
    assert "words, people and facts exactly" in prompt and "style note" in prompt


@pytest.mark.parametrize("notes,bad", [
    ("Copied unchanged; output is 1672x941 rather than requested 1920x1080, and Boyd’s expression "
     "differs from the source.", True),
    ("Face identity not preserved for the judge.", True),
    ("The model changed the defendant's face slightly.", True),
    ("Copied unchanged; output is 1672x941 rather than requested 1920x1080.", False),
    ("Did not change the faces; text only.", False),
    (None, False),
])
def test_runner_notes_about_changed_faces_fail_qc(notes, bad):
    assert bool(cover_gen.runner_note_problem(notes)) is bad


def _fake_measure(monkeypatch, boyd_cos, boyd_style_cos):
    faces = [{"box": [100, 50, 200, 260], "cut_by_frame": False, "match": "defendant", "cosine": 0.8,
              "cosine_other": {"boyd": 0.1}},
             {"box": [100, 1200, 200, 260], "cut_by_frame": False, "match": "boyd", "cosine": boyd_cos,
              "cosine_other": {} if boyd_style_cos is None else {"boyd": boyd_style_cos}}]
    fakes = dict(
        text_geometry=lambda bgr, cfg: {"found": True, "touches_margin": False, "height_frac": 0.1,
                                        "bbox": [10, 900, 1000, 1000]},
        ocr_words=lambda bgr, w: [("WHY", 0.9)],
        _norm_tokens=lambda s: ["why"],
        recovered_copy_words=lambda expected, ocr: {0},
        faces_and_identity=lambda bgr, refs, cfg, others=None: {"faces": faces},
        text_face_overlap=lambda tg, faces: 0.0)
    for name, fn in fakes.items():
        monkeypatch.setattr(image_gen, name, fn)


@pytest.mark.parametrize("boyd_cos,style_cos,ok", [
    (0.891, 0.522, True),      # crowbar cover: Boyd came from the hearing
    (0.673, 0.688, False),     # crowbar A_base: Boyd copied from the style reference
    (0.80, 0.71, False),       # closer to the hearing, but not by the 0.10 margin
    (0.80, None, False),       # nothing to compare against is not a pass
])
def test_boyd_from_source_gate(tmp_path, monkeypatch, boyd_cos, style_cos, ok):
    _fake_measure(monkeypatch, boyd_cos, style_cos)
    img = tmp_path / "short_cover.jpg"
    Image.new("RGB", (1080, 1920)).save(img)
    report = cover_gen.quality_checks("cover", img, {"text": "WHY", "refs": {}, "orientation": "portrait",
                                                      "runner_notes": "Copied unchanged."}, settings())
    gates = {g["gate"]: g for g in report["gates"]}
    assert gates["boyd_from_source"]["ok"] is ok
    assert gates["runner_notes_clean"]["ok"] is True
    assert gates["layout_defendant_top"]["ok"] is True


def test_runner_note_gate_fails_the_report(tmp_path, monkeypatch):
    _fake_measure(monkeypatch, 0.9, 0.5)
    img = tmp_path / "short_cover.jpg"
    Image.new("RGB", (1080, 1920)).save(img)
    report = cover_gen.quality_checks("cover", img, {"text": "WHY", "refs": {}, "orientation": "portrait",
                                                      "runner_notes": "Boyd's expression differs from the source."},
                                      settings())
    gates = {g["gate"]: g for g in report["gates"]}
    assert gates["runner_notes_clean"]["ok"] is False and report["ok"] is False
    assert "expression differs" in gates["runner_notes_clean"]["detail"]


def test_identity_floor_and_style_refs():
    s = settings()
    assert s["identity_min"] >= 0.70                    # Moore approved Boyd 0.878-0.908 still passes
    assert s["boyd_source_margin"] == pytest.approx(0.10)
    assert set(s["style_refs"]) == {"short"}            # no landscape A/B/C style ref any more
    assert all(cover_gen._resolve(p).is_file() for p in s["style_refs"]["short"])
    assert cover_gen._resolve(s["style_boyd_ref"]).is_file()


def test_review_sheet_shows_failures_and_notes_without_dead_space(tmp_path, monkeypatch):
    thumbs = tmp_path / "thumbs"
    (thumbs / "receipts").mkdir(parents=True)
    Image.new("RGB", (1080, 1920), (60, 60, 60)).save(tmp_path / "short_cover.jpg")
    (thumbs / "receipts" / "cover.json").write_text(json.dumps({
        "qc": {"gates": [{"gate": "critical_copy_words_visible", "ok": False, "detail": "missing ['90']"},
                         {"gate": "text_present", "ok": True, "detail": "fine"}]},
        "runner_notes": "Boyd's expression differs from the source."}), encoding="utf-8")
    drawn = []
    real_text = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text",
                        lambda self, xy, text, *a, **k: (drawn.append(text), real_text(self, xy, text, *a, **k))[1])
    out = cover_gen.review_sheet(tmp_path)
    joined = " | ".join(drawn)
    assert "Short cover" in joined
    assert "FAIL critical_copy_words_visible" in joined and "text_present" not in joined
    assert "runner: Boyd's expression differs" in joined
    with Image.open(out) as im:
        assert im.width <= 420 and im.height <= 900   # the cover column plus its caption, no black band


def test_an_uncanny_cover_face_is_remade_within_the_approval(tmp_path, frames, monkeypatch):
    """Nathan 2026-10-01: "make sure that never happens to any thumbnail" - a cover whose face fails
    boydclips.face_gate is made again while the approval's images last; the last verdict sits in its QC."""
    from boydclips import face_gate
    verdicts = iter([{"ok": False, "faces": [], "why": "Judge Boyd: airbrushed"},
                     {"ok": True, "faces": [], "why": ""}])
    monkeypatch.setattr(face_gate, "check", lambda generated, sources, backend=None: next(verdicts))
    manifest = make_bundle(tmp_path)
    summary = cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=3, qc=qc_ok, s=settings())
    assert summary["images_generated_total"] == 2
    rec = json.loads((manifest.parent / "thumbs" / "receipts" / "cover.json").read_text(encoding="utf-8"))
    assert any(g["gate"] == "faces_natural" and g["ok"] for g in rec["qc"]["gates"])


def test_a_cover_face_that_stays_uncanny_is_kept_only_as_failed_qc(tmp_path, frames, monkeypatch):
    from boydclips import face_gate
    monkeypatch.setattr(face_gate, "check", lambda generated, sources, backend=None:
                        {"ok": False, "faces": [], "why": "Judge Boyd: airbrushed"})
    manifest = make_bundle(tmp_path)
    summary = cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, qc=qc_ok, s=settings())
    assert summary["images_generated_total"] == 1                       # never past the approval
    rec = json.loads((manifest.parent / "thumbs" / "receipts" / "cover.json").read_text(encoding="utf-8"))
    assert rec["qc"]["ok"] is False and any(g["gate"] == "faces_natural" and not g["ok"] for g in rec["qc"]["gates"])


def test_paid_cover_preflight_preserves_pending_and_art_without_calling_runner(tmp_path, frames, monkeypatch):
    from boydclips import llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(llm, "thumbnail_generation_enabled", lambda: False)
    manifest = make_bundle(tmp_path)
    pending = manifest.parent / "thumbs/PENDING.json"
    prior_pending, prior_manifest = pending.read_bytes(), manifest.read_bytes()
    accepted = manifest.parent / "short_cover.jpg"
    accepted.write_bytes(b"accepted art must remain unchanged")
    runner = cover_gen.CodexRunner(settings())
    monkeypatch.setattr(runner, "generate", lambda *a: pytest.fail("preflight called paid image runner"))
    with pytest.raises(cover_gen.CoverGenError, match="Generation route pending"):
        cover_gen.approve_and_generate(manifest, runner, max_images=3, qc=qc_ok, s=settings())
    assert pending.read_bytes() == prior_pending and manifest.read_bytes() == prior_manifest
    assert accepted.read_bytes() == b"accepted art must remain unchanged"
    route = json.loads((pending.parent / "GENERATION_ROUTE_PENDING.json").read_text())
    assert route["images_generated_total"] == 0 and "native image-tool handoff" in route["reason"]
    assert not (pending.parent / "generation_log.json").exists()


def test_unknown_face_review_keeps_one_safe_candidate_and_receipt_without_retry(tmp_path, frames, monkeypatch):
    from boydclips import face_gate, llm
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    manifest = make_bundle(tmp_path)
    runner = cover_gen.FakeRunner()
    monkeypatch.setattr(face_gate, "check", lambda *a, **k: pytest.fail("disabled generation called vision face review"))
    monkeypatch.setattr(face_gate, "face_sharpness", lambda *a: [500])
    summary = cover_gen.approve_and_generate(manifest, runner, max_images=3, qc=qc_ok, s=settings())
    assert len(runner.calls) == 1 and summary["images_generated_total"] == 1
    receipt = json.loads(Path(summary["receipts"]["cover"]).read_text())
    assert receipt["review_status"] == "manual_review_required" and receipt["qc"]["ok"] is False
    assert any(g["gate"] == "faces_natural" and g["ok"] is None for g in receipt["qc"]["gates"])
    short = json.loads(manifest.read_text())["outputs"]["short"]
    assert Path(short["vertical_thumbnail"]["file_path"]).is_file()
    with pytest.raises(readiness.ReadinessError, match="visual review"):
        readiness._require_cover_review(short)


def test_new_safe_candidate_does_not_replace_existing_art_or_receipt(tmp_path, frames, monkeypatch):
    from boydclips import face_gate, llm
    manifest = make_bundle(tmp_path)
    first = cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, qc=qc_ok, s=settings())
    first_receipt = Path(first["receipts"]["cover"])
    first_bytes = first_receipt.read_bytes()
    record = json.loads(first_bytes)
    bundle = json.loads(manifest.read_text())
    bundle["outputs"]["short_cover"] = dict(bundle["outputs"]["short"]["vertical_thumbnail"])
    manifest.write_text(json.dumps(bundle))
    cover_gen.record_review(manifest)
    approved = json.loads(manifest.read_text())["outputs"]
    preserved = {p: p.read_bytes() for p in (Path(record["output"]["path"]), Path(record["native"]["path"]))}
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(face_gate, "check", lambda *a, **k: {
        "ok": None, "status": "manual_review_required", "faces": [], "why": "manual look needed"})
    second = cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=3, qc=qc_ok, s=settings())
    assert Path(second["receipts"]["cover"]) != first_receipt
    assert first_receipt.read_bytes() == first_bytes
    assert all(p.read_bytes() == content for p, content in preserved.items())
    assert json.loads(Path(second["receipts"]["cover"]).read_text())["review_status"] == "manual_review_required"
    outputs = json.loads(manifest.read_text())["outputs"]
    assert outputs["short"]["vertical_thumbnail"] == approved["short"]["vertical_thumbnail"]
    assert outputs["short_cover"] == approved["short_cover"]
    candidate = outputs["short"]["vertical_thumbnail_candidate"]
    assert candidate["visual_review"] is None and candidate["short_sha256"] == approved["short"]["vertical_thumbnail"]["short_sha256"]
    assert cover_gen.status(manifest)["candidate"]["file_path"] == candidate["file_path"]
    before_review = manifest.read_bytes()
    with pytest.raises(cover_gen.CoverGenError, match="accept-qc-failures"):
        cover_gen.record_review(manifest)
    assert manifest.read_bytes() == before_review
    cover_gen.record_review(manifest, accept_qc_failures=True)
    promoted = json.loads(manifest.read_text())["outputs"]
    assert promoted["short"]["vertical_thumbnail"]["file_path"] == candidate["file_path"]
    assert promoted["short"]["vertical_thumbnail"]["visual_review"]["sha256"] == candidate["sha256"]
    assert "vertical_thumbnail_candidate" not in promoted["short"] and "short_cover_candidate" not in promoted
    readiness._require_cover_review(promoted["short"])


@pytest.mark.parametrize("changed", ["candidate", "source", "short"])
def test_changed_candidate_or_source_cannot_replace_accepted_binding(tmp_path, frames, monkeypatch, changed):
    from boydclips import llm
    manifest = make_bundle(tmp_path)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=1, qc=qc_ok, s=settings())
    cover_gen.record_review(manifest)
    selected = json.loads(manifest.read_text())["outputs"]["short"]["vertical_thumbnail"]
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=3, qc=qc_ok, s=settings())
    after_generation = manifest.read_bytes()
    short = json.loads(after_generation)["outputs"]["short"]
    candidate = short["vertical_thumbnail_candidate"]
    if changed == "candidate":
        target = Path(candidate["file_path"])
    elif changed == "short":
        target = Path(short["file_path"])
    else:
        target = Path(json.loads(Path(candidate["receipt_path"]).read_text())["inputs"][0]["path"])
    target.write_bytes(b"changed after generation")
    with pytest.raises(cover_gen.CoverGenError, match="changed|not the file|current Short"):
        cover_gen.record_review(manifest, accept_qc_failures=True)
    assert manifest.read_bytes() == after_generation
    assert json.loads(manifest.read_text())["outputs"]["short"]["vertical_thumbnail"] == selected
