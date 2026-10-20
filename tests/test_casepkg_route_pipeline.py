"""Pipeline, upload packaging and CLI on the case-file route (Nathan 2026-09-29:
the posting gate uses "the one that works best" - the case-file package - and
"kill the older version your version is it": it is the only long-form route)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate
from PIL import Image

from boydclips import cli, cover_gen, longform, pipeline, readiness, upload_packaging
from boydclips.config import load_config
from boydclips.discover import Docket

from test_casepkg_route_readiness import THUMB, TITLE, add_case_package
from test_daily_v1_readiness import allow_video_probe, make_bundle
from test_short_first import CASE, DOCKET, LONG, _longform_ok, _pipe

PAIRS = [{"label": x, "title": f"Old title {x}", "thumbnail_text": f"OLD {x}"} for x in "ABC"]
PKG = {"summary": "summary", "short_title": "Short title here", "hook_line": "hook", "short_cover_text": "COVER"}
# What locked_packaging.produce() returns before pipeline._short_copy_only strips the A/B/C.
RAW = {**PKG, "longform_title": "Old long title", "packaging_pairs": PAIRS, "recommended_pair": "A"}


def _bare_pipe():
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    return pipe


def _case_block(review: Path) -> dict:
    return {"title": TITLE, "thumb_text": THUMB, "dir": str(review.parent / (review.name + "_package")),
            "review_dir": str(review)}


def _images(folder: Path, labels="ABC"):
    folder.mkdir(parents=True, exist_ok=True)
    for label, color in zip(labels, ("orange", "purple", "gray")):
        Image.new("RGB", (1280, 720), color).save(folder / f"{label}.jpg")


def test_packaging_and_upload_txt_lead_with_the_case_package(tmp_path):
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    (review / "short.mp4").write_bytes(b"s")
    _bare_pipe()._write_packaging_txt(review, Docket("vid", "d", 3600, "2026-09-29", "morning"),
                                      {"start_s": 10.0, "proceeding_type": "plea"}, PKG,
                                      {"case_package": _case_block(review)})
    packaging = (review / "PACKAGING.txt").read_text(encoding="utf-8")
    assert packaging.splitlines()[0] == f"TITLE: {TITLE}"
    assert f"THUMBNAIL WORDS: {THUMB}" in packaging and f"LONG TITLE: {TITLE}" in packaging
    assert "TITLE_A" not in packaging and "Old title A" not in packaging
    upload = (review / "UPLOAD.txt").read_text(encoding="utf-8")
    assert TITLE in upload and "case-file thumbnails A.jpg, B.jpg, C.jpg" in upload
    assert "pairs A, B, C" not in upload and "boyd package" in upload       # not generated yet


@pytest.mark.parametrize("pkg", [PKG, RAW])
def test_without_a_package_no_old_abc_is_printed_or_offered(tmp_path, pkg):
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    _bare_pipe()._write_packaging_txt(review, Docket("vid", "d", 3600, "2026-09-29", "morning"),
                                      {"start_s": 10.0, "proceeding_type": "plea"}, pkg,
                                      {"case_package": {"error": "SystemExit: no concepts.json"}})
    packaging = (review / "PACKAGING.txt").read_text(encoding="utf-8")
    assert packaging.startswith("TITLE + THUMBNAILS: case-file package missing (SystemExit: no concepts.json)")
    assert "boyd package" in packaging and "LONG TITLE: PENDING - case-file package" in packaging
    for old in ("TITLE_A", "THUMB_A", "Old title", "Old long title", "RECOMMENDED_PAIR", "OLD A"):
        assert old not in packaging
    upload = (review / "UPLOAD.txt").read_text(encoding="utf-8")
    assert "boyd package" in upload and "pairs A, B, C" not in upload and "Recommended" not in upload


def test_only_the_short_cover_is_prepared_from_a_frame(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cover_gen, "prepare", lambda *a, **k: calls.append((a, k)) or {})
    monkeypatch.setattr(cover_gen, "bind_cover", lambda *a: {"generation_status": cover_gen.PENDING})
    review = tmp_path / "2026-09-29_vid_10"
    result = {"short": {"file_path": str(review / "short.mp4")}}
    _bare_pipe()._default_short_cover(tmp_path / "s.mp4", 0.0, {}, review, PKG, result)
    assert len(calls) == 1 and calls[0][1] == {}                     # no landscape / A/B/C switches
    assert result["short"]["vertical_thumbnail_required"] is True
    assert result["short"]["vertical_thumbnail"]["generation_status"] == cover_gen.PENDING
    assert not hasattr(pipeline.Pipeline, "_produce_thumbnail")


def test_short_copy_drops_the_old_abc_fields():
    assert pipeline._short_copy_only(RAW) == PKG


def test_full_run_stores_the_case_title_and_records_the_package(tmp_path, monkeypatch):
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))

    def fake_case_package(review_dir, *a):
        order.append("case_package")
        a[4]["case_package"] = _case_block(Path(review_dir))

    pipe._case_package = fake_case_package
    result = pipe.produce(DOCKET, CASE)
    assert order.index("case_package") < order.index("longform") < order.index("thumbnail")
    assert result["longform"]["title"] == TITLE
    assert pipe.store.save_clip.call_args.args[4] == TITLE
    written = pipe._write_manifest.call_args.args[4]
    assert written["case_package"]["title"] == TITLE


def test_manifest_records_the_case_package(tmp_path):
    src = (Path(pipeline.__file__).read_text(encoding="utf-8"))
    # Both manifest writers carry case_package (readiness reads it from there).
    assert src.count('"case_package": result.get("case_package")') == 2


def test_review_copy_includes_the_package_files(tmp_path, monkeypatch):
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    (review / "short.mp4").write_bytes(b"short")
    pkg = review.parent / (review.name + "_package")
    _images(pkg)
    (pkg / "TITLE.txt").write_text(TITLE, encoding="utf-8")
    (pkg / "CASE_FILE.md").write_text("# case", encoding="utf-8")
    monkeypatch.setattr(pipeline, "REVIEW_INBOX", tmp_path / "inbox")
    monkeypatch.setattr(pipeline, "BOYD_TODAY_INBOX", tmp_path / "today")
    report = _bare_pipe()._copy_review_package(review, {"case_package": _case_block(review), "thumbnail": {}})
    assert {"A.jpg", "B.jpg", "C.jpg", "TITLE.txt", "CASE_FILE.md"} <= set(report["copied"])
    assert report["errors"] == []


def test_upload_prepare_uses_the_package_pair_and_images(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    manifest_path, longform_out, short_out = make_bundle(review)
    pkg = add_case_package(manifest_path)
    Image.new("RGB", (941, 1672), "black").save(review / "short_cover.jpg")
    evidence = readiness.approve_manifest(manifest_path, "C")
    store = SimpleNamespace(decision_for_artifact=lambda *a: "approved")
    checked = readiness.validate_publish_bundle(longform_out, short_out, store=store)
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "desk")
    prepared = upload_packaging.prepare(checked)
    assert prepared["selected_pair"]["title"] == TITLE
    assert prepared["selected_pair"]["thumbnail"] == str((pkg / "C.jpg").resolve())
    folder = Path(prepared["desktop_case_folder"])
    assert (folder / "TITLE.txt").is_file()
    assert readiness.sha256_file(folder / "B.jpg") == readiness.sha256_file(pkg / "B.jpg")
    assert evidence["bundle_hash"] == checked["bundle_hash"]


def test_thumbs_reviewed_records_the_package_look(tmp_path, monkeypatch, capsys):
    allow_video_probe(monkeypatch)
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    manifest_path, _l, _s = make_bundle(review)
    add_case_package(manifest_path, reviewed=False)
    code = cli.main(["thumbs", "--manifest", str(manifest_path), "--reviewed"])
    assert code == 0, capsys.readouterr()
    items = json.loads(manifest_path.read_text(encoding="utf-8"))["case_package"]["visual_review"]["items"]
    assert set(items) == set("ABC") and all(i["phone_size"] == "passed" for i in items.values())


def test_upload_apply_runs_the_native_test_or_falls_back_on_one_video(tmp_path, monkeypatch):
    """Moved from the archived locked-route tests: Test & Compare runs on the ONE
    uploaded video with the package's A/B/C; unavailable = the selected pair, the
    other two saved; never a second upload."""
    from unittest.mock import Mock
    allow_video_probe(monkeypatch)
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    manifest_path, longform_out, short_out = make_bundle(review)
    add_case_package(manifest_path)
    Image.new("RGB", (941, 1672), "black").save(review / "short_cover.jpg")
    readiness.approve_manifest(manifest_path, "C")
    checked = readiness.validate_publish_bundle(longform_out, short_out,
                                                store=SimpleNamespace(decision_for_artifact=lambda *a: "approved"))
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "desk")
    prepared = upload_packaging.prepare(checked)
    publisher = SimpleNamespace(publish=Mock(side_effect=AssertionError("no second upload")),
                                test_and_compare=Mock(return_value={
                                    "status": "running", "video_id": "one-video", "labels": ["A", "B", "C"],
                                    "matched_pairs": True, "verified": True}))
    assert upload_packaging.apply(publisher, "one-video", prepared)["status"] == "running"
    assert [v["label"] for v in publisher.test_and_compare.call_args.args[1]] == list("ABC")
    publisher.test_and_compare.return_value = {"status": "unavailable", "reason": "channel ineligible"}
    receipt = upload_packaging.apply(publisher, "one-video", prepared)
    assert receipt["status"] == "fallback_C" and all(Path(p).is_file() for p in receipt["saved"])
    publisher.publish.assert_not_called()
    publisher.test_and_compare.return_value = {"status": "running", "video_id": "another-video"}
    with pytest.raises(ValueError, match="same video"):
        upload_packaging.apply(publisher, "one-video", prepared)


def test_upload_refuses_evidence_without_a_case_package(tmp_path):
    with pytest.raises(ValueError, match="case-file package"):
        upload_packaging.prepare({"packaging": {"packaging_pairs": PAIRS, "recommended_pair": "A"},
                                  "thumbnails": {}, "manifest_path": str(tmp_path / "manifest.json"),
                                  "selected_label": "A"})
