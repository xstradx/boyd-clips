"""Approval/publish gate on the case-file package (Nathan 2026-09-29: switch the
posting gate to "the one that works best"). A manifest with a successful
case_package posts that package's one title with A/B/C.jpg; the old locked
A/B/C route stays accepted for manifests without one."""
import json
from pathlib import Path

import pytest
from PIL import Image

from boydclips import readiness
from test_daily_v1_readiness import Decisions, allow_video_probe, make_bundle

TITLE = "Inmate Tries to Fire His Lawyer on the Day of His Trial"
THUMB = "WANTS A NEW LAWYER"


def add_case_package(manifest_path: Path, *, images=("A", "B", "C"), title=TITLE, thumb=THUMB,
                     reviewed=True, defendant=None, thumbnail_block=False) -> Path:
    review = manifest_path.parent
    pkg = review.parent / (review.name + "_package")
    pkg.mkdir(exist_ok=True)
    for label, color in zip("ABC", ("orange", "purple", "gray")):
        if label in images:
            Image.new("RGB", (1280, 720), color).save(pkg / f"{label}.jpg")
    (pkg / "TITLE.txt").write_text(title + "\n", encoding="utf-8")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["case_package"] = {"title": title, "thumb_text": thumb, "dir": str(pkg), "review_dir": str(review)}
    if defendant:
        data["case"]["defendant_name"] = defendant
    if thumbnail_block:
        data["outputs"]["thumbnail"] = {"mode": readiness.CASE_PACKAGE_MODE, "status": "candidate",
                                        "dir": str(pkg), "candidates": {}, "file_path": None}
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    if reviewed and all((pkg / f"{x}.jpg").is_file() for x in "ABC"):
        readiness.record_case_package_review(manifest_path)
    return pkg


@pytest.fixture()
def bundle(tmp_path, monkeypatch):
    allow_video_probe(monkeypatch)
    review = tmp_path / "2026-09-29_vid_10"
    review.mkdir()
    return make_bundle(review)


def test_case_package_wins_approval_and_publish(bundle):
    manifest_path, longform, short = bundle
    pkg = add_case_package(manifest_path)
    evidence = readiness.approve_manifest(manifest_path, "B")
    assert evidence["title"] == TITLE                                   # not "Distinct title B"
    assert evidence["thumbnail"] == str((pkg / "B.jpg").resolve())
    store = Decisions()
    store.approved.add(("video:10", evidence["bundle_hash"]))
    checked = readiness.validate_publish_bundle(longform, short, store=store)
    assert checked["thumbnail"] == str((pkg / "B.jpg").resolve())
    assert {p["title"] for p in checked["pairs"].values()} == {TITLE}
    assert set(checked["thumbnails"]) == set("ABC")


def test_missing_package_image_fails_loudly(bundle):
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, images=("A", "B"))
    with pytest.raises(readiness.ReadinessError, match=r"C\.jpg.*boyd package .* --approve"):
        readiness.approve_manifest(manifest_path, "A")


def test_package_images_need_nathans_review(bundle):
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, reviewed=False)
    with pytest.raises(readiness.ReadinessError, match="full-size and phone-size"):
        readiness.approve_manifest(manifest_path, "A")


def test_defendant_name_in_case_title_is_refused(bundle):
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, title="Smith Tries to Fire His Lawyer", defendant="STATE v. John Smith",
                     reviewed=False)
    with pytest.raises(readiness.ReadinessError, match="defendant's name"):
        readiness.approve_manifest(manifest_path, "A")


def test_uncensored_profanity_in_case_title_is_refused(bundle):
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, title="He Told Judge Boyd to Fuck Off", reviewed=False)
    with pytest.raises(readiness.ReadinessError, match="profanity"):
        readiness.approve_manifest(manifest_path, "A")


def test_candidate_stage_accepts_a_pending_package_with_a_note(bundle):
    """The pipeline writes a case-package thumbnail block with no images yet: the
    old route would refuse it as a bare legacy thumbnail."""
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, images=(), thumbnail_block=True)
    readiness.stamp_manifest(manifest_path)
    out = readiness.validate_candidate_bundle(manifest_path)
    assert out["ready"] is True and out["thumbnails"] == {}
    assert any("boyd package" in note for note in out["notes"])


def test_image_changed_after_approval_blocks_publish(bundle):
    manifest_path, longform, short = bundle
    pkg = add_case_package(manifest_path)
    evidence = readiness.approve_manifest(manifest_path, "A")
    store = Decisions()
    store.approved.add(("video:10", evidence["bundle_hash"]))
    Image.new("RGB", (1280, 720), "white").save(pkg / "C.jpg")
    with pytest.raises(readiness.ReadinessError, match="changed"):
        readiness.validate_publish_bundle(longform, short, store=store)


def test_old_route_still_approves_without_a_case_package(bundle):
    manifest_path, _longform, _short = bundle
    evidence = readiness.approve_manifest(manifest_path, "B")
    assert evidence["title"] == "Distinct title B"
