"""Thumbnails generated from real frames (cover_gen), behind a spend gate.

Nathan, 2026-09-28: arrow on the A (Audit) landscape thumbnail ONLY; the Short
cover puts the defendant on top. Every cover he loved was image-model
generation from a real hearing frame plus style references (the Moore recipe);
the local compositor was rejected 2026-09-24. These tests pin:

* the daily/case run stops at "generation pending" and never calls a runner;
* pending is NOT a candidate-readiness failure, but approval/publish refuse it;
* the arrow is planned, prompted and measured on A only;
* B and C are text-only edits of the same A_base;
* the cover text is <=4 words and is checked before any frame is touched;
* a FakeRunner run writes complete receipts and delivery-size files;
* publish needs Nathan's review, bound to the exact bytes;
* small faces are never upscaled in the frame prep;
* the Codex runner uses its own model key, not the Claude brain.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from boydclips import cover_gen, locked_packaging as locked, pipeline, readiness, thumbnail
from boydclips.config import load_config

TEXT = "Why did you never report? I revoke your probation. I sentence you to eight months in state jail."
FIELDS = {"violation": "never reporting", "outcome": "eight months", "hook_line": "Why did you never report?"}
BRAIN = {"A": "Judge Boyd Grills Man Who Never Reported to Probation",
         "B": "Judge Boyd Revokes Probation and Gives Him EIGHT MONTHS",
         "C": "Judge Boyd SNAPS at Probationer Who Skipped Every Check-In",
         "B_thumb": "8 months in jail", "C_banner": "never reported"}
SMALL_FACE = (210.0, 160.0, 72.0, 80.0)      # the 63-83 px faces the compositor blew up 4-6x


def qc_ok(step, final, ctx, s):
    return {"ok": True, "gates": [{"gate": "stub", "ok": True, "detail": "test"}]}


def qc_flags(step, final, ctx, s):
    return {"ok": False, "gates": [{"gate": "identity_boyd", "ok": False, "detail": "test flag"}]}


class Decisions:
    def __init__(self):
        self.approved = set()

    def decision_for_artifact(self, case_key, artifact_hash):
        return "approved" if (case_key, artifact_hash) in self.approved else None


class NoArrowRunner(cover_gen.FakeRunner):
    """A model that 'forgets' the arrow: the arrow edit returns its base unchanged."""
    def generate(self, job, workdir):
        if job.kind == "arrow_edit":
            job = cover_gen.Job(**{**job.__dict__, "kind": "text_edit", "text": job.text})
        return super().generate(job, workdir)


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
    return locked.build(FIELDS, TEXT, titles=titles)


def make_bundle(tmp_path: Path, frames: Path) -> tuple[Path, dict, dict]:
    review = tmp_path / "review"
    review.mkdir(exist_ok=True)
    (tmp_path / "source.mp4").write_bytes(b"source fixture; frames are stubbed")
    pkg = make_pkg()
    pkg["tags"] = ["judge boyd", "probation"]
    case = {"start_s": 10.0, "end_s": 610.0, "hook_start_s": 20.0}
    prepared = cover_gen.prepare(tmp_path / "source.mp4", 0.0, case, pkg, review, tcfg())
    block = cover_gen.pending_block(prepared, pkg)
    longform = review / "longform.mp4"
    short = review / "short.mp4"
    longform.write_bytes(b"fixture long-form")
    short.write_bytes(b"fixture short")
    # A Short that passes the one Short validator (merged 2026-09-28): the
    # thumbnail tests are about thumbnails, so the Short is a known-good one.
    validator_evidence = json.loads((Path(__file__).parent / "fixtures" / "short_validator_evidence.json")
                                    .read_text(encoding="utf-8"))
    short_out = {"clip_id": "video:10:short", "file_path": str(short),
                 "duration_s": validator_evidence["duration_s"],
                 "source_case_key": "video:10", "vertical_thumbnail_required": True,
                 "vertical_thumbnail": cover_gen.bind_cover(review, pkg, short)}
    longform_out = {"clip_id": "video:10:longform", "file_path": str(longform), "duration_s": 600,
                    "title": pkg["longform_title"]}
    manifest = {
        "status": "candidate", "review_required": True,
        "source": {"video_id": "video"},
        "case": {"start_s": 10.0, "end_s": 610.0, "story_windows": [[10.0, 610.0]]},
        "safety": {"safety_pass": True},
        "models": {"analysis_model": str(load_config().require("analysis.model")), "prompt_versions": {}},
        "packaging": pkg,
        "short_editor": {"ok": True, "render_qc": [{"gate": "fixture", "ok": True}],
                         "visual_qc": {"ok": True, "checks": [{"check": "fixture", "ok": True}]},
                         "validator": {"ok": True, "evidence": validator_evidence}},
        "outputs": {"longform": longform_out, "short": short_out, "thumbnail": block},
    }
    path = review / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    readiness.stamp_manifest(path)
    return path, longform_out, short_out


@pytest.fixture(autouse=True)
def no_probe(monkeypatch):
    monkeypatch.setattr(readiness, "probe_video", lambda path: {
        "duration_s": 1.0, "video": {"codec": "h264"}, "audio": {"codec": "aac"}})


@pytest.fixture
def no_spend(monkeypatch):
    """Any runner call during the daily/case run is a spend-gate breach."""
    def boom(*a, **k):
        raise AssertionError("a runner was called without an approval")
    monkeypatch.setattr(cover_gen.CodexRunner, "generate", boom)
    monkeypatch.setattr(cover_gen.FakeRunner, "generate", boom)


# ---------------------------------------------------------------- spend gate


def test_case_run_prepares_pending_package_and_calls_no_runner(tmp_path, frames, no_spend):
    pipe = object.__new__(pipeline.Pipeline)
    config = {"packaging.thumbnail": tcfg()}
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: config.get(key, default))
    review = tmp_path / "review"
    review.mkdir()
    pkg = make_pkg()
    block = pipe._produce_thumbnail(tmp_path / "source.mp4", 0.0, {"start_s": 10, "hook_start_s": 20},
                                    pkg, review)
    assert block["mode"] == cover_gen.MODE and block["generation_status"] == cover_gen.PENDING
    assert block["candidates"] == {} and block["file_path"] is None and block["complete"] is False
    thumbs = review / "thumbs"
    record = json.loads((thumbs / "PENDING.json").read_text(encoding="utf-8"))
    assert [row["step"] for row in record["plan"]] == ["A_base", "B", "C", "A", "cover"]
    assert record["estimated_images"] == 5 and "--approve" in record["approve_command"]
    for row in record["plan"]:
        prompt = (thumbs / row["prompt_file"]).read_text(encoding="utf-8")
        assert cover_gen._text_sha(prompt) == row["prompt_sha256"]
        for item in row["inputs"]:
            if item["role"] != "edit_base":
                assert cover_gen.sha256(Path(item["path"])) == item["sha256"]
    assert (thumbs / "PENDING.md").read_text(encoding="utf-8").startswith("# THUMBNAILS - GENERATION PENDING")
    assert not (thumbs / "native").exists() and not (thumbs / "receipts").exists()
    assert not list(review.glob("*.jpg")) and not list(review.glob("[ABC].png"))


def test_produce_writes_a_pending_package_that_candidate_readiness_accepts(tmp_path, frames, monkeypatch, no_spend):
    """Audit finding #1: the daily run could never pass readiness because the
    cover review was written "pending" and readiness demanded "passed". Here
    the REAL _produce_thumbnail, _default_short_cover and _write_manifest run;
    the thumbnail/cover blocks they write pass the candidate checks while
    pending, and the approval/publish check refuses them."""
    from test_vertical_source import _harness, _case, _docket
    pipe = _harness(tmp_path, monkeypatch, [], {}, vertical="ok")
    del pipe._produce_thumbnail                  # the harness mocks it; use the real one
    harness_short = pipe._short_banger      # the one live Short route since 2026-09-28

    def short(*args, **kwargs):
        harness_short(*args, **kwargs)
        Path(args[-1]["short"]["file_path"]).write_bytes(b"rendered short fixture")

    pipe._short_banger = short
    result = pipe.produce(_docket(), _case())
    data = json.loads((Path(result["review_dir"]) / "manifest.json").read_text(encoding="utf-8"))
    thumb, short_out = data["outputs"]["thumbnail"], data["outputs"]["short"]
    assert thumb["mode"] == cover_gen.MODE and thumb["generation_status"] == cover_gen.PENDING
    assert short_out["vertical_thumbnail"]["generation_status"] == cover_gen.PENDING
    assert readiness._require_candidates(thumb) == {}
    readiness._require_vertical_short_thumbnail(short_out)          # pending is not a failure
    assert set(readiness._require_packaging_pairs(data)) == set("ABC")
    with pytest.raises(readiness.ReadinessError, match="pending generation"):
        readiness._require_publishable_thumbnails(data)
    assert "THUMBNAILS-PENDING.md" in result["review_copy"]["today_copied"]


def test_short_only_cover_is_pending_then_generated_and_reviewed(tmp_path, frames):
    pipe = object.__new__(pipeline.Pipeline)
    config = {"packaging.thumbnail": tcfg()}
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: config.get(key, default))
    review = tmp_path / "review"
    review.mkdir()
    short = review / "short.mp4"
    short.write_bytes(b"short-only fixture")
    pkg = {"short_cover_text": "EIGHT MONTHS", "hook_line": "Why did you never report?"}
    cover = pipe._short_only_cover(tmp_path / "source.mp4", 0.0, {"start_s": 10, "hook_start_s": 20},
                                   review, pkg, short)
    assert cover["generation_status"] == cover_gen.PENDING and cover["file_path"] is None
    record = json.loads((review / "thumbs" / "PENDING.json").read_text(encoding="utf-8"))
    assert [row["step"] for row in record["plan"]] == ["cover"]      # no A/B/C in a short-only run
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


def test_compositor_only_runs_with_the_flag(tmp_path, frames, monkeypatch):
    pipe = object.__new__(pipeline.Pipeline)
    called = []
    monkeypatch.setattr(thumbnail, "build_locked_pairs", lambda *a: called.append("compositor") or {"mode": "x"})
    monkeypatch.setattr(cover_gen, "prepare", lambda *a, **k: called.append("prepare") or
                        {"record": {"approve_command": "c", "estimated_images": 5}, "path": "p", "sha256": "s"})
    for flag, expected in ((False, "prepare"), (True, "compositor")):
        config = {"packaging.thumbnail": {**tcfg(), "local_compositor": flag}}
        pipe.cfg = SimpleNamespace(get=lambda key, default=None, c=config: c.get(key, default))
        called.clear()
        pipe._produce_thumbnail(tmp_path / "s.mp4", 0.0, {"hook_start_s": 1}, make_pkg(), tmp_path)
        assert called == [expected]


def test_pipeline_ignores_a_local_vertical_directive_by_default(tmp_path, monkeypatch):
    pipe = object.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(get=lambda key, default=None: {"packaging.thumbnail": tcfg()}.get(key, default))
    monkeypatch.setattr(pipeline.short_thumbnail, "build",
                        lambda *a, **k: pytest.fail("local stacked-frame cover built by default"))
    assert pipe._produce_short_vertical_thumbnail(tmp_path / "short.mp4", {"hook_text": "X Y"}, tmp_path) is None


def test_approval_budget_is_enforced_before_any_call(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    runner = cover_gen.FakeRunner()
    with pytest.raises(cover_gen.CoverGenError, match="covers 4 image"):
        cover_gen.approve_and_generate(manifest, runner, max_images=4, qc=qc_ok, s=settings())
    assert runner.calls == []


# ---------------------------------------------------------------- readiness vs publish


def test_pending_is_not_a_readiness_failure_but_approval_and_publish_refuse(tmp_path, frames):
    manifest, longform, short = make_bundle(tmp_path, frames)
    checked = readiness.validate_candidate_bundle(manifest, probe=False)
    assert checked["ready"] is True and checked["thumbnails"] == {}
    assert any("generation PENDING" in note for note in checked["notes"])
    with pytest.raises(readiness.ReadinessError, match="pending generation"):
        readiness.approve_manifest(manifest, "B", probe=False)
    with pytest.raises(readiness.ReadinessError, match="pending generation"):
        readiness.validate_publish_bundle(longform, short, store=Decisions())


def test_pending_package_that_changed_or_lost_an_input_is_a_readiness_failure(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    thumbs = manifest.parent / "thumbs"
    prompt = thumbs / "prompts" / "B.txt"
    original = prompt.read_text(encoding="utf-8")
    prompt.write_text(original + " Add a circle.", encoding="utf-8")
    with pytest.raises(readiness.ReadinessError, match="prompt for B changed"):
        readiness.validate_candidate_bundle(manifest, probe=False)
    prompt.write_text(original, encoding="utf-8")
    readiness.validate_candidate_bundle(manifest, probe=False)          # positive control
    (thumbs / "inputs" / "style_landscape_1.jpg").unlink()
    with pytest.raises(readiness.ReadinessError, match="style_ref is missing"):
        readiness.validate_candidate_bundle(manifest, probe=False)


def test_fake_runner_end_to_end_writes_receipts_and_publish_needs_the_review(tmp_path, frames):
    manifest, longform, short = make_bundle(tmp_path, frames)
    runner = cover_gen.FakeRunner()
    summary = cover_gen.approve_and_generate(manifest, runner, max_images=5, qc=qc_ok, s=settings())
    assert summary["steps"] == ["A_base", "B", "C", "A", "cover"]
    assert summary["images_generated_total"] == 5 and summary["model_calls_used"] == 5
    review = manifest.parent
    thumbs = review / "thumbs"
    for step in summary["steps"]:
        rec = json.loads((thumbs / "receipts" / f"{step}.json").read_text(encoding="utf-8"))
        assert rec["receipt_type"] == cover_gen.RECEIPT_TYPE and rec["model"] == "fake-image-model"
        assert rec["prompt"] and cover_gen._text_sha(rec["prompt"]) == rec["prompt_sha256"]
        assert rec["native"]["sha256"] == cover_gen.sha256(Path(rec["native"]["path"]))
        native = (1672, 941) if rec["orientation"] == "landscape" else (941, 1672)
        assert tuple(rec["native"]["size"]) == native
        if rec["kind"] == "composite":
            assert rec["source_frame"]["sha256"] and rec["style_refs"]
            assert all(ref["sha256"] for ref in rec["style_refs"])
    for name, size in (("A.jpg", (1280, 720)), ("B.jpg", (1280, 720)), ("C.jpg", (1280, 720)),
                       ("short_cover.jpg", (1080, 1920))):
        with Image.open(review / name) as im:
            assert im.size == size                      # resized from the model's native size
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["outputs"]["thumbnail"]["generation_status"] == cover_gen.GENERATED
    assert data["outputs"]["short"]["vertical_thumbnail"]["generation_status"] == cover_gen.GENERATED

    checked = readiness.validate_candidate_bundle(manifest, probe=False)
    assert set(checked["thumbnails"]) == set("ABC")
    assert any("review is still required" in note for note in checked["notes"])
    with pytest.raises(readiness.ReadinessError, match="visual review"):
        readiness.approve_manifest(manifest, "B", probe=False)

    cover_gen.record_review(manifest)
    evidence = readiness.approve_manifest(manifest, "B", probe=False)
    store = Decisions()
    store.approved.add((evidence["case_key"], evidence["bundle_hash"]))
    checked = readiness.validate_publish_bundle(longform, short, store=store)
    assert checked["selected_label"] == "B"

    # Delivery keeps each file's real type: JPEGs are never renamed '.png'.
    from boydclips import upload_packaging
    import boydclips.upload_packaging as up
    desktop = tmp_path / "Desktop"
    original = up.desktop
    up.desktop = lambda: desktop
    try:
        prepared = upload_packaging.prepare(checked)
    finally:
        up.desktop = original
    assert {Path(p).name for p in prepared["delivered"].values()} == {"A.jpg", "B.jpg", "C.jpg"}
    case_folder = Path(prepared["desktop_case_folder"])
    assert (case_folder / "short_cover.jpg").is_file() and not (case_folder / "A.png").exists()

    # Negative control: a thumbnail touched after the review is refused.
    with Image.open(review / "C.jpg") as im:
        im.convert("RGB").transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(review / "C.jpg", quality=95)
    with pytest.raises(readiness.ReadinessError):
        readiness.validate_publish_bundle(longform, short, store=store)


def test_generation_refreshes_the_desktop_package_and_retires_another_cases_root_images(
        tmp_path, frames, monkeypatch):
    """2026-09-28 audit: after --approve the Desktop copies kept THUMBNAILS-PENDING.md
    and no images, PACKAGING/UPLOAD named .png files that do not exist, and the
    BOYD TODAY root still showed A/B/C.png from a different case."""
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["case"]["defendant_name"] = "Jane Sample"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    inbox, today = tmp_path / "inbox", tmp_path / "today"
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", inbox)
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", today)
    today.mkdir()
    Image.new("RGB", (1280, 720), "red").save(today / "A.png")          # another case's set
    (today / "CURRENT-PACKAGING.txt").write_text("Case: some other case\n", encoding="utf-8")
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    case_dir = today / manifest.parent.name

    pipe.refresh_review_package(manifest)                          # pending: the note, no images
    assert (case_dir / "THUMBNAILS-PENDING.md").is_file()
    assert not (today / "A.png").exists() and not (today / "CURRENT-PACKAGING.txt").exists()
    assert next((today / "superseded-packaging").rglob("A.png")).is_file()   # moved aside, not lost

    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=5, qc=qc_ok, s=settings())
    report = pipe.refresh_review_package(manifest)
    assert report["errors"] == [] and report["today_errors"] == []
    for folder in (inbox / manifest.parent.name, case_dir):
        names = {p.name for p in folder.iterdir()}
        assert {"A.jpg", "B.jpg", "C.jpg", "short_cover.jpg", "SHORT_DESCRIPTION.txt"} <= names
        assert "THUMBNAILS-PENDING.md" not in names and not names & {"A.png", "B.png", "C.png"}
    root = {p.name for p in today.iterdir() if p.is_file()}
    assert {"A.jpg", "B.jpg", "C.jpg", "short_cover.jpg", "CURRENT-PACKAGING.txt"} <= root
    assert str(case_dir) in (today / "CURRENT-PACKAGING.txt").read_text(encoding="utf-8")
    review = manifest.parent
    packaging = (review / "PACKAGING.txt").read_text(encoding="utf-8")
    upload = (review / "UPLOAD.txt").read_text(encoding="utf-8")
    recommended = data["packaging"]["recommended_pair"]
    assert "- A.jpg" in packaging and "- short_cover.jpg" in packaging and ".png" not in packaging
    assert "Jane Sample" not in packaging and "CASE:" not in packaging
    assert f"{recommended}.jpg" in upload and "SHORT, after the long-form is up" in upload
    assert "Cover: short_cover.jpg" in upload and "Not Made for Kids" in upload
    short_description = (review / "SHORT_DESCRIPTION.txt").read_text(encoding="utf-8")
    assert "PASTE-LONG-FORM-URL-HERE" in short_description
    assert "Why did you never report?" in short_description


def test_approval_checks_the_existing_stamp_before_restamping(tmp_path, frames):
    """2026-09-28 audit: approve_manifest stamped first, so a long-form swapped
    after the stamp was hashed fresh and integrity always passed."""
    manifest, longform, _short = make_bundle(tmp_path, frames)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=5, qc=qc_ok, s=settings())
    cover_gen.record_review(manifest)
    Path(longform["file_path"]).write_bytes(b"a different long-form")
    with pytest.raises(readiness.ReadinessError, match="longform hash changed after manifest stamp"):
        readiness.approve_manifest(manifest, "B", probe=False)
    Path(longform["file_path"]).write_bytes(b"fixture long-form")
    assert readiness.approve_manifest(manifest, "B", probe=False)["bundle_hash"]   # positive control


def test_b_and_c_are_text_only_edits_of_the_same_a_base(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    runner = cover_gen.FakeRunner()
    cover_gen.approve_and_generate(manifest, runner, max_images=5, qc=qc_ok, s=settings())
    thumbs = manifest.parent / "thumbs"
    base = json.loads((thumbs / "receipts" / "A_base.json").read_text(encoding="utf-8"))
    by_step = {job.step: job for job in runner.calls}
    for step in ("B", "C", "A"):
        job = by_step[step]
        assert job.inputs[0] == ("edit_base", thumbs / "native" / "A_base.png")
        rec = json.loads((thumbs / "receipts" / f"{step}.json").read_text(encoding="utf-8"))
        assert rec["edit_base"]["sha256"] == base["native"]["sha256"]
        assert rec["kind"] == ("arrow_edit" if step == "A" else "text_edit")
    assert "Text only change" in by_step["B"].brief and "Text only change" in by_step["C"].brief
    # Negative control: a B that is not an edit of this A_base is refused.
    b_path = thumbs / "receipts" / "B.json"
    rec = json.loads(b_path.read_text(encoding="utf-8"))
    rec["edit_base"]["sha256"] = "0" * 64
    b_path.write_text(json.dumps(rec), encoding="utf-8")
    with pytest.raises(readiness.ReadinessError, match="not an edit of this set's A_base"):
        readiness.validate_candidate_bundle(manifest, probe=False)


# ---------------------------------------------------------------- the arrow rule


def test_arrow_is_planned_and_prompted_on_a_only(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    thumbs = manifest.parent / "thumbs"
    record = json.loads((thumbs / "PENDING.json").read_text(encoding="utf-8"))
    arrows = {row["step"]: row["arrow"] for row in record["plan"]}
    assert arrows == {"A_base": False, "B": False, "C": False, "A": True, "cover": False}
    prompts = {row["step"]: (thumbs / row["prompt_file"]).read_text(encoding="utf-8") for row in record["plan"]}
    assert "Add exactly ONE simple arrow" in prompts["A"] and "pointing at the defendant" in prompts["A"]
    assert "no arrow" in prompts["A_base"]
    for step in ("B", "C"):
        assert "Do not add any other words, arrow" in prompts[step]
    assert "No arrow anywhere on the cover" in prompts["cover"]
    assert "defendant in a tight recognizable photographic head-and-shoulders crop in the TOP half" in prompts["cover"]
    assert "Judge Stephanie Boyd, in her black robe, in the BOTTOM half" in prompts["cover"]
    # Negative control: a plan with an arrow on B is refused.
    bad = json.loads(json.dumps(record))
    next(row for row in bad["plan"] if row["step"] == "B")["arrow"] = True
    (thumbs / "PENDING.json").write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(cover_gen.CoverGenError, match="arrow on A only"):
        cover_gen.check_pending(thumbs / "PENDING.json")


@pytest.mark.parametrize("runner, message", [
    (cover_gen.FakeRunner(extra_arrow_on=("B",)), "B carries an arrow-like red mark"),
    (cover_gen.FakeRunner(extra_arrow_on=("C",)), "C carries an arrow-like red mark"),
    (NoArrowRunner(), "A has no measurable red arrow"),
])
def test_measured_arrow_must_be_on_a_and_absent_from_b_and_c(tmp_path, frames, runner, message):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    cover_gen.approve_and_generate(manifest, runner, max_images=5, qc=qc_ok, s=settings())
    with pytest.raises(readiness.ReadinessError, match=message):
        readiness.validate_candidate_bundle(manifest, probe=False)


def test_correct_arrow_measures_pass(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=5, qc=qc_ok, s=settings())
    thumbs = manifest.parent / "thumbs"
    frac = {step: json.loads((thumbs / "receipts" / f"{step}.json").read_text(encoding="utf-8"))
            ["arrow_measure"]["largest_blob_frac"] for step in "ABC"}
    s = settings()
    assert frac["A"] >= s["arrow_min_frac"]
    assert frac["B"] <= s["arrow_absent_max_frac"] and frac["C"] <= s["arrow_absent_max_frac"]
    assert readiness.validate_candidate_bundle(manifest, probe=False)["ready"] is True


def test_arrow_measure_ignores_a_rerendered_orange_shirt_and_finds_one_red_arrow(tmp_path):
    """Moore's B was called an arrow by a channel-threshold rule: its orange jail
    shirt (about 195,65,20) re-rendered across the red line. Hue does not."""
    base = Image.new("RGB", (1280, 720), (60, 60, 70))
    ImageDraw.Draw(base).rectangle((100, 300, 500, 720), fill=(195, 65, 20))
    base.save(tmp_path / "base.png")
    shifted = base.copy()
    ImageDraw.Draw(shifted).rectangle((110, 290, 510, 720), fill=(205, 71, 30))
    shifted.save(tmp_path / "rerender.png")
    arrow = base.copy()
    ImageDraw.Draw(arrow).polygon([(600, 80), (760, 80), (760, 50), (860, 120), (760, 190), (760, 160), (600, 160)],
                                  fill=(230, 25, 25))
    arrow.save(tmp_path / "arrow.png")
    s = settings()
    assert cover_gen.arrow_measure(tmp_path / "rerender.png", tmp_path / "base.png")["largest_blob_frac"] \
        <= s["arrow_absent_max_frac"]
    assert cover_gen.arrow_measure(tmp_path / "arrow.png", tmp_path / "base.png")["largest_blob_frac"] \
        >= s["arrow_min_frac"]


# ---------------------------------------------------------------- cover text


def test_cover_text_is_b_thumb_and_at_most_four_words_before_any_frame(tmp_path, monkeypatch):
    assert make_pkg()["short_cover_text"] == "8 MONTHS IN JAIL"          # brain-written B_thumb
    assert locked.build(FIELDS, TEXT)["short_cover_text"] == "EIGHT MONTHS"   # no brain copy: the duration
    locked.validate(make_pkg())
    assert cover_gen.require_cover_text("four years") == "FOUR YEARS"
    for bad in ("", "ONE TWO THREE FOUR FIVE SIX"):
        with pytest.raises(cover_gen.CoverGenError, match="1-5 words"):
            cover_gen.require_cover_text(bad)
    monkeypatch.setattr(thumbnail, "prepare_packaging_frames",
                        lambda *a, **k: pytest.fail("frames extracted before the cover text was checked"))
    long_pkg = dict(make_pkg(), short_cover_text="HE GOT EIGHT MONTHS IN THE JAIL")
    with pytest.raises(cover_gen.CoverGenError, match="1-5 words"):
        cover_gen.prepare(tmp_path / "s.mp4", 0.0, {"hook_start_s": 1}, long_pkg, tmp_path, tcfg())


def test_cover_lines_follow_the_moore_split():
    assert cover_gen.cover_lines("REPORTING IS SO EASY") == (["REPORTING", "IS SO EASY"], ["SO", "EASY"])
    assert cover_gen.cover_lines("FOUR YEARS")[0] == ["FOUR", "YEARS"]
    assert cover_gen.cover_lines("REVOKED") == (["REVOKED"], ["REVOKED"])


# ---------------------------------------------------------------- frames, review, runner


def test_small_faces_are_never_upscaled(tmp_path, frames):
    manifest, _longform, _short = make_bundle(tmp_path, frames)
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
    manifest, _longform, _short = make_bundle(tmp_path, frames)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=5, qc=qc_flags, s=settings())
    with pytest.raises(cover_gen.CoverGenError, match="accept-qc-failures"):
        cover_gen.record_review(manifest)
    review = cover_gen.record_review(manifest, accept_qc_failures=True)
    assert set(review["items"]) == {"A", "B", "C", "cover"}
    assert review["qc_failures_accepted"]
    data = json.loads(manifest.read_text(encoding="utf-8"))
    current = {k: data["outputs"]["thumbnail"]["candidates"][k] for k in "ABC"}
    cover_gen.verify_review(data["outputs"]["thumbnail"]["visual_review"], current)
    Path(current["A"]).write_bytes(Path(current["B"]).read_bytes())
    with pytest.raises(cover_gen.CoverGenError, match="changed after its visual review"):
        cover_gen.verify_review(data["outputs"]["thumbnail"]["visual_review"], current)


def test_codex_runner_uses_its_own_model_key_not_the_claude_brain(tmp_path, monkeypatch):
    s = settings()
    brain = str(load_config().require("packaging.thumbnail.direct.model"))
    assert s["codex_model"] != brain            # direct.model is the Claude brain; codex would reject it
    seen = {}

    def fake_run_codex(prompt, attachments, workdir, cfg, extra_args=None, schema=None):
        seen.update(prompt=prompt, attachments=attachments, cfg=cfg, schema=schema)
        Image.new("RGB", (1672, 941)).save(workdir / "A_base.png")
        return {"file": "A_base.png", "images_generated_total": 1, "notes": "ok", "_log": "log"}

    td = cover_gen._thumb_direct()
    monkeypatch.setattr(td, "run_codex", fake_run_codex)
    frame = tmp_path / "frame.png"
    Image.new("RGB", (1920, 1080)).save(frame)
    job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief="BRIEF TEXT",
                        text="WHY?", inputs=[("source_frame", frame)], out_name="A_base.png")
    result = cover_gen.CodexRunner(s).generate(job, tmp_path / "work")
    assert seen["cfg"]["model"] == s["codex_model"] and seen["cfg"]["model"] != brain
    assert seen["cfg"]["stage_max_side"] >= 1920          # the 1920x1080 frame is staged whole
    assert json.loads(Path(seen["schema"]).read_text(encoding="utf-8")) == cover_gen.GEN_SCHEMA
    assert seen["attachments"] == [("input_1_source_frame", frame)]
    assert "exactly ONCE" in seen["prompt"] and "BRIEF TEXT" in seen["prompt"]
    assert result["images_generated_total"] == 1 and Path(result["file"]).is_file()


def test_generated_cover_needs_9x16_and_its_receipt(tmp_path, frames):
    manifest, _longform, short = make_bundle(tmp_path, frames)
    cover_gen.approve_and_generate(manifest, cover_gen.FakeRunner(), max_images=5, qc=qc_ok, s=settings())
    data = json.loads(manifest.read_text(encoding="utf-8"))
    vertical = data["outputs"]["short"]["vertical_thumbnail"]
    assert vertical["layout"] == cover_gen.COVER_LAYOUT and vertical["arrow"] is False
    readiness._require_vertical_short_thumbnail(data["outputs"]["short"])
    with pytest.raises(readiness.ReadinessError, match="pending generation|visual review"):
        readiness._require_cover_review(data["outputs"]["short"])
    Image.new("RGB", (1920, 1080)).save(vertical["file_path"])      # replaced by a landscape image
    with pytest.raises(readiness.ReadinessError, match="not the file its generation receipt recorded"):
        readiness._require_vertical_short_thumbnail(data["outputs"]["short"])


# ---------------------------------------------------------------- crowbar audit 2026-09-28


def _prompt_inputs():
    return [{"role": "source_frame"}, {"role": "style_ref"}, {"role": "identity_defendant"},
            {"role": "identity_boyd"}]


def test_prompts_take_faces_from_the_hearing_with_the_searched_look():
    copy = cover_gen.package_copy(make_pkg())
    looked = {"defendant_side": "left", "expression": {"defendant_profile": "nervous"}}
    for prompt in (cover_gen.prompt_a_base(copy, _prompt_inputs(), looked, settings()),
                   cover_gen.prompt_cover(copy, _prompt_inputs(), looked, settings())):
        assert "glasses" not in prompt                  # Moore's glasses; this hearing had none
        assert "never a style reference" in prompt and "ONLY from input 1" in prompt
        assert "mid-sentence facing the camera" in prompt and "looking nervous" in prompt
        assert "never softened to neutral" in prompt
        assert "invent" not in prompt.lower().replace("invented bars", "").replace("invented furniture", "")
    unsearched = cover_gen.prompt_a_base(copy, _prompt_inputs(), {"defendant_side": "left"}, settings())
    assert "mid-sentence" not in unsearched and "Keep them exactly" in unsearched


def test_codex_runner_prompt_matches_the_style_note():
    job = cover_gen.Job(step="A_base", kind="composite", orientation="landscape", brief="B",
                        text="WHY?", inputs=[], out_name="A_base.png")
    prompt = cover_gen.CodexRunner(settings()).prompt(job)
    assert "do not add, drop or reword" not in prompt
    assert "words, people and facts exactly" in prompt and "style note" in prompt


@pytest.mark.parametrize("notes,bad", [
    ("Copied unchanged; output is 1672x941 rather than requested 1920x1080, and Boyd\u2019s expression "
     "differs from the source.", True),
    ("Face identity not preserved for the judge.", True),
    ("The model changed the defendant's face slightly.", True),
    ("Copied unchanged; output is 1672x941 rather than requested 1920x1080.", False),
    ("Added one red arrow pointing at the defendant; copied the generated PNG without further edits.", False),
    ("Did not change the faces; text only.", False),
    (None, False),
])
def test_runner_notes_about_changed_faces_fail_qc(notes, bad):
    assert bool(cover_gen.runner_note_problem(notes)) is bad


def _fake_td(boyd_cos, boyd_style_cos):
    faces = [{"box": [100, 50, 200, 260], "cut_by_frame": False, "match": "defendant", "cosine": 0.8,
              "cosine_other": {"boyd": 0.1}},
             {"box": [700, 50, 200, 260], "cut_by_frame": False, "match": "boyd", "cosine": boyd_cos,
              "cosine_other": {} if boyd_style_cos is None else {"boyd": boyd_style_cos}}]
    return SimpleNamespace(
        text_geometry=lambda bgr, cfg: {"found": True, "touches_margin": False, "height_frac": 0.1,
                                        "bbox": [10, 600, 1200, 680]},
        ocr_words=lambda bgr, w: [("WHY", 0.9)],
        _norm_tokens=lambda s: ["why"],
        recovered_copy_words=lambda expected, ocr: {0},
        faces_and_identity=lambda bgr, refs, cfg, others=None: {"faces": faces},
        text_face_overlap=lambda tg, faces: 0.0)


@pytest.mark.parametrize("boyd_cos,style_cos,ok", [
    (0.891, 0.522, True),      # crowbar cover: Boyd came from the hearing
    (0.673, 0.688, False),     # crowbar A_base: Boyd copied from the style reference
    (0.80, 0.71, False),       # closer to the hearing, but not by the 0.10 margin
    (0.80, None, False),       # nothing to compare against is not a pass
])
def test_boyd_from_source_gate(tmp_path, monkeypatch, boyd_cos, style_cos, ok):
    monkeypatch.setattr(cover_gen, "_thumb_direct", lambda: _fake_td(boyd_cos, style_cos))
    img = tmp_path / "A.jpg"
    Image.new("RGB", (1280, 720)).save(img)
    report = cover_gen.quality_checks("A_base", img, {"text": "WHY", "refs": {}, "orientation": "landscape",
                                                       "runner_notes": "Copied unchanged."}, settings())
    gates = {g["gate"]: g for g in report["gates"]}
    assert gates["boyd_from_source"]["ok"] is ok
    assert gates["runner_notes_clean"]["ok"] is True


def test_runner_note_gate_fails_the_report(tmp_path, monkeypatch):
    monkeypatch.setattr(cover_gen, "_thumb_direct", lambda: _fake_td(0.9, 0.5))
    img = tmp_path / "A.jpg"
    Image.new("RGB", (1280, 720)).save(img)
    report = cover_gen.quality_checks("A_base", img, {"text": "WHY", "refs": {}, "orientation": "landscape",
                                                       "runner_notes": "Boyd's expression differs from the source."},
                                      settings())
    gates = {g["gate"]: g for g in report["gates"]}
    assert gates["runner_notes_clean"]["ok"] is False and report["ok"] is False
    assert "expression differs" in gates["runner_notes_clean"]["detail"]


def test_identity_floor_and_style_refs():
    s = settings()
    assert s["identity_min"] >= 0.70                    # Moore approved Boyd 0.878-0.908 still passes
    assert s["boyd_source_margin"] == pytest.approx(0.10)
    land = [cover_gen._resolve(p) for p in s["style_refs"]["landscape"]]
    assert all(p.is_file() and "no_boyd" in p.name for p in land)
    assert cover_gen._resolve(s["style_boyd_ref"]).is_file()


def test_review_sheet_shows_titles_failures_and_notes_without_dead_space(tmp_path, monkeypatch):
    thumbs = tmp_path / "thumbs"
    (thumbs / "receipts").mkdir(parents=True)
    for key, name in cover_gen.FINAL_NAMES.items():
        Image.new("RGB", (1080, 1920) if key == "cover" else (1280, 720), (60, 60, 60)).save(tmp_path / name)
    (thumbs / "PENDING.json").write_text(json.dumps({"copy": {k: {"title": f"Title {k}"} for k in "ABC"}}),
                                         encoding="utf-8")
    (thumbs / "receipts" / "B.json").write_text(json.dumps({
        "qc": {"gates": [{"gate": "critical_copy_words_visible", "ok": False, "detail": "missing ['90']"},
                         {"gate": "text_present", "ok": True, "detail": "fine"}]},
        "runner_notes": "Boyd's expression differs from the source."}), encoding="utf-8")
    drawn = []
    real_text = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text",
                        lambda self, xy, text, *a, **k: (drawn.append(text), real_text(self, xy, text, *a, **k))[1])
    out = cover_gen.review_sheet(tmp_path)
    joined = " | ".join(drawn)
    for title in ("A: Title A", "B: Title B", "C: Title C"):
        assert title in joined
    assert "FAIL critical_copy_words_visible" in joined and "text_present" not in joined
    assert "runner: Boyd's expression differs" in joined
    with Image.open(out) as im:
        assert im.height <= 790                     # the cover column (720) plus its caption, no black band
