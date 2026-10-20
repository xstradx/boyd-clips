"""Repair one existing Short using its selected hearing and cached source.

No discovery, case substitution, long-form, thumbnail generation or packaging
rewrite. The previous revision stays intact. The repaired cut still requires
review, including whether the preserved copy fits its changed dialogue.
"""
from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path

from . import case_lock, discover, readiness, render
from .transcribe import Transcript


def repair(pipe, review: Path, reason: str) -> dict:
    review = Path(review).resolve()
    if not reason.strip():
        raise ValueError("a Short repair needs the requested correction in --reason")
    with case_lock.folder(review):
        manifest_path = review / "manifest.json"
        original = json.loads(manifest_path.read_text(encoding="utf-8"))
        src = original["source"]
        key = original["case"]["case_key"]
        if case_lock.folder_key(review) != key:
            raise ValueError("review folder and manifest identify different hearings")
        source = Path(src["file_path"])
        if not source.is_absolute():
            source = pipe.cfg.root / source
        if not source.is_file() or not src.get("sha256") or readiness.sha256_file(source) != src["sha256"]:
            raise ValueError("the saved source is missing or changed; repair will not select/download a replacement")
        provenance = original.get("transcript") or {}
        transcript_path = Path(provenance.get("cache_file") or "")
        if not transcript_path.is_absolute():
            transcript_path = pipe.cfg.root / transcript_path
        if not transcript_path.is_file():
            raise ValueError("the saved transcript is missing; repair needs the exact original transcript")
        transcript = Transcript.from_json(transcript_path.read_text(encoding="utf-8"))
        transcript.cache_path = str(transcript_path)
        if transcript.video_id != src["video_id"] or transcript.sha256() != provenance.get("sha256"):
            raise ValueError("saved transcript identity or hash changed; repair stopped")
        case = pipe.store.get_case(key)
        if not case:
            raise ValueError(f"selected hearing {key} is not in the local store")
        case = {**case, **original["case"], "edit_request": reason.strip(),
                "previous_edit": (original.get("outputs", {}).get("short") or {}).get("edit_plan")}
        from .house import house_dir
        package = house_dir(review).with_name(house_dir(review).name.removesuffix("_house") + "_package")
        case_file = package / "CASE_FILE.md"
        if case_file.is_file():
            case["case_file"] = case_file.read_text(encoding="utf-8")
        pkg = copy.deepcopy(original["packaging"])
        if not pkg.get("short_title"):
            raise ValueError("saved Short title is missing; repair will not invent a replacement")
        # Every attempt is a new revision; a failed repair cannot destroy the
        # last usable cut or somebody's manual edit.
        target = review.with_name(review.name + "_repair_" + uuid.uuid4().hex[:10])
        target.mkdir()
        request = {"case_key": key, "reason": reason.strip(), "source_manifest": str(manifest_path),
                   "source_manifest_sha256": readiness.sha256_file(manifest_path), "status": "running"}
        receipt = target / "REPAIR.json"
        receipt.write_text(json.dumps(request, indent=2), encoding="utf-8")
        result = {"workflow": "short_only", "case_key": key, "review_dir": target,
                  "package": pkg, "longform": None, "short": None}
        try:
            cfg = dict(pipe.cfg.require("output.short"))
            crop = render.detect_content_crop(source) if cfg.get("autocrop", True) else None
            pipe._manifest_transcript = provenance
            pipe._short_banger(source, float(src["offset_s"]), case, key, pkg, target,
                               cfg, crop, crop, transcript, result)
            if not result.get("short"):
                raise ValueError((result.get("short_editor") or {}).get("refusal") or "Short repair produced no cut")
            result["short"]["title"] = pkg["short_title"]
            result["short"]["vertical_thumbnail"] = copy.deepcopy(original.get("outputs", {}).get("short_cover") or {})
            result["vertical_source"] = copy.deepcopy(original.get("outputs", {}).get("vertical_source") or {})
            result["packaging_held"] = {"reason": "Preserved title and cover: review their fit to the repaired cut before release."}
            docket = discover.Docket(src["video_id"], src.get("title", ""), float(case["end_s"]),
                                      src.get("docket_date"), src.get("session", "unknown"))
            pipe._write_short_only_manifest(target, docket, case, source, float(src["offset_s"]), pkg, result)
            pipe._copy_review_package(target, result)
            request["status"] = "candidate"
            return result
        except BaseException as exc:
            request.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            raise
        finally:
            receipt.write_text(json.dumps(request, indent=2), encoding="utf-8")
