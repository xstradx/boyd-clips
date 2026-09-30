import json
from pathlib import Path

import pytest
from PIL import Image

from boydclips import cli, readiness
from boydclips.config import load_config
from boydclips.state import Store


def configured_model(key: str) -> str:
    """The model this project is configured to run.

    2026-09-16: these fixtures used to hard-code "gpt-5.6-sol". That model is
    unreachable from this PC (`codex login` reports "ChatGPT login is
    disabled"), so pinning it in fixtures made the suite assert a world that
    cannot exist. Reading the configured value keeps the same guarantee — a
    bundle naming a different model still refuses — without hard-coding a
    retired name.
    """
    return str(load_config().require(key))


class Decisions:
    def __init__(self):
        self.approved = set()

    def decision_for_artifact(self, case_key, artifact_hash):
        return "approved" if (case_key, artifact_hash) in self.approved else None


PACKAGE_TITLE = "The Missing Phone Story Changed This Whole Court Hearing"


def package_dir(review: Path) -> Path:
    return review.parent / (review.name + "_package")


def make_bundle(tmp_path: Path, *, reviewed: bool = True):
    """A long-form bundle on the only long-form route: the case-file package
    (tools/package_case.py) with its A/B/C.jpg + TITLE.txt, reviewed by Nathan."""
    longform = tmp_path / "longform.mp4"
    short = tmp_path / "short.mp4"
    longform.write_bytes(b"fixture long-form")
    short.write_bytes(b"fixture short")
    pkg = package_dir(tmp_path)
    pkg.mkdir(exist_ok=True)
    for label, color in zip("ABC", ("red", "green", "blue")):
        Image.new("RGB", (1280, 720), color).save(pkg / f"{label}.jpg")
    (pkg / "TITLE.txt").write_text(PACKAGE_TITLE + "\n", encoding="utf-8")
    manifest = {
        "status": "candidate",
        "review_required": True,
        "source": {"video_id": "video"},
        "case": {"start_s": 10.0, "end_s": 610.0, "story_windows": [[10.0, 610.0]]},
        "safety": {"safety_pass": True},
        "models": {"analysis_model": configured_model("analysis.model"), "prompt_versions": {}},
        "packaging": {
            "hook_verified": True,
            "tags": ["judge boyd", "phone dispute"],
            "short_title": "The Missing Phone Story Changed This Court Hearing",
        },
        "case_package": {"title": PACKAGE_TITLE, "thumb_text": "WHERE IS THE PHONE", "dir": str(pkg),
                         "review_dir": str(tmp_path), "mode": readiness.CASE_PACKAGE_MODE,
                         "slots": {label: {"title": PACKAGE_TITLE, "thumb_text": f"TEXT {label}"}
                                   for label in "ABC"}},
        "short_editor": {
            "ok": True,
            "render_qc": [{"gate": "fixture", "ok": True}],
            "visual_qc": {"ok": True, "checks": [{"check": "fixture", "ok": True}]},
            "validator": {"evidence": json.loads((Path(__file__).parent / "fixtures"
                                                  / "short_validator_evidence.json").read_text(encoding="utf-8"))},
        },
        "outputs": {
            "longform": {"clip_id": "video:10:longform", "file_path": str(longform), "duration_s": 600},
            "short": {"clip_id": "video:10:short", "file_path": str(short), "duration_s": 45,
                      "source_case_key": "video:10"},
            "thumbnail": {"mode": readiness.CASE_PACKAGE_MODE, "status": "candidate", "dir": str(pkg),
                          "candidates": {}, "file_path": None},
        },
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    if reviewed:
        readiness.record_case_package_review(manifest_path)
    return manifest_path, manifest["outputs"]["longform"], manifest["outputs"]["short"]


def make_old_abc_bundle(tmp_path: Path):
    """The retired shape: locked/direct_gen A/B/C pairs, no case-file package."""
    manifest_path, longform, short = make_bundle(tmp_path, reviewed=False)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    del data["case_package"]
    candidates = {}
    for label, color in zip("ABC", ("red", "green", "blue")):
        path = tmp_path / f"thumb_{label}.jpg"
        Image.new("RGB", (1280, 720), color).save(path)
        candidates[label] = str(path)
    data["packaging"]["packaging_pairs"] = [
        {"label": label, "title": f"Distinct title {label}", "thumbnail_text": f"TEXT {label}",
         "reason": f"reason {label}"} for label in "ABC"]
    data["outputs"]["thumbnail"] = {"file_path": candidates["A"], "status": "candidate", "candidates": candidates,
                                    "mode": "direct_gen", "model": "claude-opus-5-5", "complete": True,
                                    "variants": {label: {"title": f"Distinct title {label}"} for label in "ABC"}}
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    return manifest_path, longform, short


def make_short_only_bundle(tmp_path: Path, *, include_vertical: bool = True):
    short = tmp_path / "short.mp4"
    short.write_bytes(b"fixture short")
    vertical = tmp_path / "vertical_source.mp4"
    vertical.write_bytes(b"fixture vertical source")
    thumbnail = tmp_path / "thumbnail_quote.jpg"
    Image.new("RGB", (1280, 720), "red").save(thumbnail)
    outputs = {
        "short": {"clip_id": "video:10:short", "file_path": str(short), "duration_s": 45,
                  "source_case_key": "video:10"},
        "thumbnail": {"file_path": str(thumbnail), "status": "candidate"},
    }
    if include_vertical:
        outputs["vertical_source"] = {
            "file_path": str(vertical),
            "duration_s": 600,
            "sha256": readiness.sha256_file(vertical),
        }
    manifest = {
        "status": "candidate",
        "review_required": True,
        "source": {"video_id": "video"},
        "case": {"start_s": 10.0, "end_s": 610.0, "story_windows": [[10.0, 610.0]]},
        "safety": {"safety_pass": True},
        "models": {"analysis_model": configured_model("analysis.model"), "prompt_versions": {}},
        "packaging": {
            "hook_verified": True,
            "tags": ["judge boyd", "phone dispute"],
            "short_title": "The Missing Phone Story Changed This Court Hearing",
        },
        "short_editor": {
            "ok": True,
            "render_qc": [{"gate": "fixture", "ok": True}],
            "visual_qc": {"ok": True, "checks": [{"check": "fixture", "ok": True}]},
            "validator": {"evidence": json.loads((Path(__file__).parent / "fixtures"
                                                  / "short_validator_evidence.json").read_text(encoding="utf-8"))},
        },
        "outputs": outputs,
    }
    manifest_path = tmp_path / "short-only-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    return manifest_path, short, vertical


def allow_video_probe(monkeypatch):
    monkeypatch.setattr(readiness, "probe_video", lambda path: {
        "duration_s": 1.0, "video": {"codec": "h264"}, "audio": {"codec": "aac"},
    })


def test_approval_binds_exact_three_thumbnails_and_artifact_hash(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, longform, short = make_bundle(tmp_path)
    candidate = readiness.validate_candidate_bundle(manifest_path)
    assert candidate["ready"] is True and candidate["case_key"] == "video:10"
    evidence = readiness.approve_manifest(manifest_path, "B")
    store = Decisions()

    with pytest.raises(readiness.ReadinessError, match="approval ledger"):
        readiness.validate_publish_bundle(longform, short, store=store)

    store.approved.add(("video:10", evidence["bundle_hash"]))
    checked = readiness.validate_publish_bundle(longform, short, store=store)
    assert checked["thumbnail"] == str((package_dir(tmp_path) / "B.jpg").resolve())
    assert checked["title"] == PACKAGE_TITLE
    assert checked["bundle_hash"] == evidence["bundle_hash"]
    assert checked["case_key"] == "video:10"


def test_changed_artifact_fails_hash_check(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, longform, short = make_bundle(tmp_path)
    evidence = readiness.approve_manifest(manifest_path, "A")
    store = Decisions()
    store.approved.add(("video:10", evidence["bundle_hash"]))
    Path(short["file_path"]).write_bytes(b"changed after approval")

    with pytest.raises(readiness.ReadinessError, match="hash changed"):
        readiness.validate_publish_bundle(longform, short, store=store)


def test_missing_short_qc_fails_closed(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, longform, short = make_bundle(tmp_path)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["short_editor"]["visual_qc"]["ok"] = False
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)

    with pytest.raises(readiness.ReadinessError, match="Short visual QC"):
        readiness.approve_manifest(manifest_path, "A")


def test_candidate_bundle_requires_the_configured_reasoning_model(tmp_path):
    manifest_path, _longform, _short = make_bundle(tmp_path)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["models"]["analysis_model"] = "legacy-model"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    with pytest.raises(readiness.ReadinessError, match="reasoning model"):
        readiness.validate_candidate_bundle(manifest_path, probe=False)

    data["models"]["analysis_model"] = configured_model("analysis.model")
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    assert readiness.validate_candidate_bundle(manifest_path, probe=False)["ready"] is True


def test_legacy_producer_bundle_is_refused_by_name_not_an_import_error(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, _longform, _short = make_bundle(tmp_path)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["short_editor"]["producer_brain_source"] = {"decision": "MAKE"}
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)

    with pytest.raises(readiness.ReadinessError, match="route removed 2026-09-29"):
        readiness.validate_candidate_bundle(manifest_path)


def test_case_package_requires_all_three_images(tmp_path):
    manifest_path, _longform, _short = make_bundle(tmp_path)
    (package_dir(tmp_path) / "C.jpg").unlink()

    with pytest.raises(readiness.ReadinessError, match=r"missing C\.jpg"):
        readiness.approve_manifest(manifest_path, "A", probe=False)


def test_old_abc_bundle_is_refused_at_every_stage(tmp_path, monkeypatch):
    """2026-09-29, Nathan: "kill the older version your version is it". A bundle
    from the locked/direct_gen A/B/C route is refused, never approved."""
    allow_video_probe(monkeypatch)
    manifest_path, longform, short = make_old_abc_bundle(tmp_path)
    for check in (lambda: readiness.validate_candidate_bundle(manifest_path),
                  lambda: readiness.approve_manifest(manifest_path, "B"),
                  lambda: readiness.validate_publish_bundle(longform, short, store=Decisions())):
        with pytest.raises(readiness.ReadinessError, match="old A/B/C packaging route"):
            check()


def test_short_only_bundle_requires_and_validates_vertical_source(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, short, vertical = make_short_only_bundle(tmp_path)

    checked = readiness.validate_candidate_bundle(manifest_path)

    assert checked["ready"] is True
    assert checked["case_key"] == "video:10"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["integrity"]["artifacts"]["vertical_source"]["sha256"] == readiness.sha256_file(vertical)
    assert "longform" not in data["integrity"]["artifacts"]

    vertical.write_bytes(b"changed after stamp")
    with pytest.raises(readiness.ReadinessError, match="vertical_source hash changed"):
        readiness.validate_candidate_bundle(manifest_path, probe=False)


def test_short_only_bundle_without_vertical_source_fails_closed(tmp_path):
    with pytest.raises(readiness.ReadinessError, match="vertical_source"):
        make_short_only_bundle(tmp_path, include_vertical=False)


def test_short_only_bundle_probes_the_vertical_source_when_requested(tmp_path, monkeypatch):
    manifest_path, short, vertical = make_short_only_bundle(tmp_path)
    probed: list[Path] = []

    def probe(path):
        probed.append(Path(path))
        return {
            "duration_s": 1.0,
            "video": {"codec": "h264", "width": 1080, "height": 1920},
            "audio": {"codec": "aac"},
        }

    monkeypatch.setattr(readiness, "probe_video", probe)

    assert readiness.validate_candidate_bundle(manifest_path)["ready"] is True
    assert probed == [short, vertical]


def test_short_only_thumbnail_must_not_be_required_for_longform_approval(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    manifest_path, _short, _vertical = make_short_only_bundle(tmp_path)

    with pytest.raises(readiness.ReadinessError, match="long-form"):
        readiness.approve_manifest(manifest_path, "A")


def test_invalid_video_bytes_fail_real_probe(tmp_path):
    manifest_path, longform, short = make_bundle(tmp_path)
    evidence = readiness.approve_manifest(manifest_path, "C", probe=False)
    store = Decisions()
    store.approved.add(("video:10", evidence["bundle_hash"]))

    with pytest.raises(readiness.ReadinessError, match="not decodable"):
        readiness.validate_publish_bundle(longform, short, store=store)


def test_artifact_approval_is_idempotent_and_hash_bound(tmp_path):
    store = Store(tmp_path / "state.db")
    store.add_docket("video", "title", "2026-09-12", 1000)
    key = store.save_case(
        "video",
        {"start_s": 10.0, "end_s": 610.0, "safety": {"safety_pass": True},
         "total_score": 90, "shortable": True},
        1,
    )
    store.record_decision(key, "approved", artifact_hash="hash-one")
    store.record_decision(key, "approved", artifact_hash="hash-one")
    store.record_decision(key, "approved", artifact_hash="hash-two")

    assert store.decision_for_artifact(key, "hash-one") == "approved"
    assert store.reliability()["total_decisions"] == 2
    store.close()


def test_approve_command_records_exact_bundle_hash(tmp_path, monkeypatch, capsys):
    cfg = load_config()
    cfg._data["paths"]["state_db"] = str(tmp_path / "approve.db")
    store = Store(cfg.path("paths.state_db"))
    store.add_docket("video", "title", "2026-09-12", 1000)
    key = store.save_case(
        "video",
        {"start_s": 10.0, "end_s": 610.0, "hook_quote": "hook",
         "safety": {"safety_pass": True}, "total_score": 90, "shortable": True},
        1,
    )
    store.save_clip(key, "longform", tmp_path / "longform.mp4", 600, "Long", "D", "v")
    store.save_clip(key, "short", tmp_path / "short.mp4", 40, "Short", "", "v")
    store.close()

    monkeypatch.setattr(cli, "load_config", lambda: cfg)
    monkeypatch.setattr(
        cli.readiness,
        "approve_manifest",
        lambda path, label: {"case_key": key, "bundle_hash": "exact-hash",
                             "thumbnail": "B.jpg", "title": "Distinct title B",
                             "manifest_path": str(path)},
    )
    args = cli.build_parser().parse_args(["approve", key, "--concept", "B"])
    assert args.func(args) == 0

    reopened = Store(cfg.path("paths.state_db"))
    assert reopened.decision_for_artifact(key, "exact-hash") == "approved"
    reopened.close()
    assert "packaging concept B" in capsys.readouterr().out
