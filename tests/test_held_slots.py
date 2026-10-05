"""A held A/B/C slot is a correct two-way test, not a failure.

spec/SPEC.md section 5 (Nathan 2026-10-05, "1 2 and 3 pls"): B is held when the hearing
has no real clash, and a slot whose faces stay unnatural is held; "a held slot means a
two-way test, which is a correct result". Before this, readiness, approval and upload all
demanded exactly A, B and C, so every held package was stuck.

A slot may be missing only when package_case wrote it into HELD.json on purpose. An image
that is missing for no recorded reason is still a bug (negative controls below).
"""
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

from boydclips import readiness, upload_packaging
from test_casepkg_route_readiness import add_case_package, bundle  # noqa: F401  (bundle is a fixture)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import package_case  # noqa: E402


def two_way_package(manifest_path: Path, held=("B",), reason="no real clash in the hearing") -> Path:
    """A package whose held slots have no image and are recorded in HELD.json."""
    shown = tuple(label for label in "ABC" if label not in held)
    pkg = add_case_package(manifest_path, images=shown, reviewed=False)
    (pkg / "HELD.json").write_text(json.dumps({"held": {label: reason for label in held}}), encoding="utf-8")
    readiness.record_case_package_review(manifest_path)
    return pkg


def test_a_held_slot_is_approved_as_a_two_way_test(bundle):  # noqa: F811
    manifest_path, longform, short = bundle
    pkg = two_way_package(manifest_path)
    candidates, pairs = readiness._require_case_package(json.loads(manifest_path.read_text(encoding="utf-8")))
    assert sorted(candidates) == ["A", "C"] and sorted(pairs) == ["A", "C"]
    evidence = readiness.approve_manifest(manifest_path, "A")
    assert evidence["thumbnail"] == str((pkg / "A.jpg").resolve())


def test_a_held_slot_cannot_be_the_selected_pair(bundle):  # noqa: F811
    manifest_path, _longform, _short = bundle
    two_way_package(manifest_path)
    with pytest.raises(readiness.ReadinessError, match="selection must be"):
        readiness.approve_manifest(manifest_path, "B")


def test_a_missing_image_with_no_held_record_is_still_a_failure(bundle):  # noqa: F811
    """Negative control: the same two images without HELD.json is the old silent-fallback bug."""
    manifest_path, _longform, _short = bundle
    add_case_package(manifest_path, images=("A", "C"), reviewed=False)
    with pytest.raises(readiness.ReadinessError, match=r"B\.jpg"):
        readiness.approve_manifest(manifest_path, "A")


def test_one_surviving_slot_is_not_a_test(bundle):  # noqa: F811
    manifest_path, _longform, _short = bundle
    pkg = add_case_package(manifest_path, images=("A",), reviewed=False)
    (pkg / "HELD.json").write_text(json.dumps({"held": {"B": "no clash", "C": "faces unnatural"}}),
                                   encoding="utf-8")
    with pytest.raises(readiness.ReadinessError, match="at least two"):
        readiness.approve_manifest(manifest_path, "A")


def test_a_stale_held_record_does_not_hide_a_real_image(bundle):  # noqa: F811
    """B was held once, then generated again: the image on disk wins, B is part of the test."""
    manifest_path, _longform, _short = bundle
    pkg = add_case_package(manifest_path, images=("A", "B", "C"), reviewed=False)
    (pkg / "HELD.json").write_text(json.dumps({"held": {"B": "held on the first run"}}), encoding="utf-8")
    readiness.record_case_package_review(manifest_path)
    candidates, _pairs = readiness._require_case_package(json.loads(manifest_path.read_text(encoding="utf-8")))
    assert sorted(candidates) == ["A", "B", "C"]


def test_package_case_records_exactly_the_slots_it_held(tmp_path):
    out = tmp_path / "pkg"
    out.mkdir()
    for label in "AC":
        (out / f"{label}.jpg").write_bytes(b"x")
    vet_result = {"failed": [], "no_clash": ["B"]}
    package_case._write_held(out, vet_result, want=list("ABC"))
    held = json.loads((out / "HELD.json").read_text(encoding="utf-8"))["held"]
    assert list(held) == ["B"] and "clash" in held["B"]
    (out / "B.jpg").write_bytes(b"x")                      # a later run makes B: it leaves the record
    package_case._write_held(out, {"failed": [], "no_clash": []}, want=["B"])
    assert json.loads((out / "HELD.json").read_text(encoding="utf-8"))["held"] == {}


def _evidence(tmp_path, labels):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    thumbs = {}
    for label, color in zip(labels, ("orange", "purple", "gray")):
        Image.new("RGB", (1280, 720), color).save(pkg / f"{label}.jpg")
        thumbs[label] = str(pkg / f"{label}.jpg")
    (pkg / "TITLE.txt").write_text("A title\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    pairs = {label: {"label": label, "title": f"Title {label}", "thumbnail_text": f"WORDS {label}"}
             for label in labels}
    return {"case_package": {"dir": str(pkg)}, "pairs": pairs, "selected_label": labels[0],
            "title": f"Title {labels[0]}", "thumbnail": thumbs[labels[0]], "thumbnails": thumbs,
            "manifest_path": str(manifest)}


class Adapter:
    def __init__(self, labels):
        self.labels = labels

    def test_and_compare(self, video_id, variants):
        return {"status": "running", "video_id": video_id, "labels": self.labels,
                "matched_pairs": True, "verified": True}


def test_upload_prepares_and_verifies_a_two_way_test(tmp_path, monkeypatch):
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    prepared = upload_packaging.prepare(_evidence(tmp_path, "AC"))
    assert [v["label"] for v in prepared["variants"]] == ["A", "C"]
    receipt = upload_packaging.apply(Adapter(["A", "C"]), "vid1", prepared)
    assert receipt["status"] == "running"


def test_upload_rejects_a_receipt_for_labels_that_were_not_uploaded(tmp_path, monkeypatch):
    """Negative control: a receipt claiming A/B/C for a two-way package must not verify."""
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    prepared = upload_packaging.prepare(_evidence(tmp_path, "AC"))
    with pytest.raises(ValueError, match="did not verify"):
        upload_packaging.apply(Adapter(["A", "B", "C"]), "vid1", prepared)


def test_upload_still_refuses_a_single_thumbnail(tmp_path, monkeypatch):
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    with pytest.raises(ValueError, match="at least two"):
        upload_packaging.prepare(_evidence(tmp_path, "A"))
