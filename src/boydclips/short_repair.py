"""Repair one existing Short using its selected hearing and cached source.

No discovery, case substitution, long-form, thumbnail generation or packaging
rewrite. The previous revision stays intact. The repaired cut still requires
review, including whether the preserved copy fits its changed dialogue.
"""
from __future__ import annotations

import copy
import json
import math
import uuid
from dataclasses import asdict
from pathlib import Path

from . import case_lock, discover, readiness, render
from .transcribe import Transcript


def save_transcript_snapshot(transcript: Transcript, review: Path) -> dict:
    """Save the actual merged words and timing metadata, never just the original cache pointer."""
    raw = json.loads(transcript.to_json())
    raw["words"] = [asdict(word) for word in transcript.words]
    path = review / "source_transcript.json"
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    transcript.cache_path = str(path.resolve())
    return transcript.provenance()


def saved_transcript(provenance: dict, root: Path, source: Path, offset: float, video_id: str) -> Transcript:
    path = Path(provenance.get("cache_file") or "")
    path = path if path.is_absolute() else root / path
    if not path.is_file():
        raise ValueError("the saved transcript is missing; repair needs the exact original transcript")
    raw = json.loads(path.read_text(encoding="utf-8"))
    transcript = Transcript.from_json(json.dumps(raw))
    if any("e" in word for word in raw["words"]):
        from .short_align import AWord
        from .transcribe import Word
        transcript.words = [AWord(**word) if "e" in word else Word(**word) for word in raw["words"]]
    transcript.cache_path = str(path)
    if transcript.sha256() != provenance.get("sha256") and (asr := provenance.get("hearing_asr")):
        # Older manifests hashed merged ASR words but pointed at the caption cache.
        # Reconstruct only from saved ASR/repair caches; a miss must never start a model.
        if asr.get("used") and asr.get("cache_file"):
            from .hearing_asr import hearing_transcript
            cache = Path(asr["cache_file"])
            cache = cache if cache.is_absolute() else root / cache
            transcript, _ = hearing_transcript(transcript, source, offset, float(asr["t0"]), float(asr["t1"]),
                                                model=asr["model"], cache_dir=cache.parent, cached_only=True)
    if transcript.video_id != video_id or transcript.sha256() != provenance.get("sha256"):
        raise ValueError("saved transcript identity or hash changed; repair stopped")
    return transcript


def _held_inputs(review: Path, root: Path) -> dict:
    """Recover a pre-manifest held attempt from its own saved inputs only.

    Older held attempts did not record input hashes. The hashes below pin the
    files available at recovery time; they do not validate their historical
    bytes. Never substitute another attempt's transcript, selection or media.
    """
    def read(name: str) -> dict:
        path = review / name
        if not path.is_file():
            raise ValueError(f"held Short repair needs its saved {name}; no replacement will be selected")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"held Short {name} is not a saved input record")
        return value

    failed, given, plan = read("FAILED.json"), read("package_input.json"), read("short_plan.json")
    key = case_lock.folder_key(review)
    video, start_key = key.rsplit(":", 1)
    if (failed.get("workflow") != "short_only" or failed.get("status") not in {"held", "failed"}
            or any(value != key for value in
                   (failed.get("case_key"), given.get("case_key"), plan.get("case_key"), plan.get("source_case_key")))
            or any(value != video for value in
                   (failed.get("video_id"), given.get("video"), plan.get("video_id")))):
        raise ValueError("held Short input records identify different hearings")
    case = failed.get("case") or {}
    lo, hi, offset = float(case["start_s"]), float(case["end_s"]), float(given["offset"])
    if not all(math.isfinite(x) for x in (lo, hi, offset)) or lo != float(start_key) or not 0 <= offset <= lo < hi:
        raise ValueError("held Short has conflicting case window or source offset")
    source = Path(given.get("section") or "")
    source = source if source.is_absolute() else root / source
    if not source.is_file():
        raise ValueError("the saved source is missing; repair will not select/download a replacement")
    side_path = Path(str(source) + ".section.json")
    if not side_path.is_file():
        raise ValueError("held Short source has no saved section identity")
    side = json.loads(side_path.read_text(encoding="utf-8"))
    if side.get("video_id") != video or float(side.get("t0_source_s", -1)) != offset:
        raise ValueError("held Short source section identifies a different video or offset")
    duration = float(readiness.probe_video(source)["duration_s"])
    if not math.isfinite(duration) or offset + duration < hi:
        raise ValueError("the saved source does not cover the held hearing")
    segments = plan.get("segments") or []
    if not segments or any(not lo <= float(row[0]) < float(row[1]) <= hi for row in segments):
        raise ValueError("held Short plan has no valid selection inside its hearing")
    raw = read("source_transcript.json")
    transcript = Transcript.from_json(json.dumps(raw))
    if transcript.video_id != video or not transcript.words or not transcript.slice(lo, hi):
        raise ValueError("held Short saved transcript is missing this hearing or has a different identity")
    transcript.cache_path = str((review / "source_transcript.json").resolve())
    source_hash = readiness.sha256_file(source)
    recovered = {
        "mode": "legacy_held_inputs", "historical_hashes_verified": False,
        "note": "Original held attempt recorded no input hashes; these hashes describe files at recovery time.",
        "input_sha256": {name: readiness.sha256_file(review / name) for name in
                         ("FAILED.json", "package_input.json", "short_plan.json", "source_transcript.json")},
        "source_sha256_at_recovery": source_hash,
        "section_record_sha256_at_recovery": readiness.sha256_file(side_path),
    }
    packaging = read("packaging_fields.json") if (review / "packaging_fields.json").is_file() else {}
    packaging.setdefault("short_title", "")
    packaging.setdefault("short_cover_text", "")
    return {
        "source": {"video_id": video, "file_path": str(source.resolve()), "sha256": source_hash,
                   "offset_s": offset, "title": failed.get("docket_title", "")},
        "case": {"case_key": key, "start_s": lo, "end_s": hi, "banger": plan.get("banger")},
        "transcript": transcript.provenance(), "packaging": packaging,
        "outputs": {"short": {"edit_plan": plan},
                    "short_cover": {"held": "Held attempt has no final cover record; packaging remains pending."}},
        "legacy_recovery": recovered,
    }


def repair(pipe, review: Path, reason: str) -> dict:
    review = Path(review).resolve()
    if not reason.strip():
        raise ValueError("a Short repair needs the requested correction in --reason")
    with case_lock.folder(review):
        manifest_path = review / "manifest.json"
        original = (json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file()
                    else _held_inputs(review, pipe.cfg.root))
        recovered = original.get("legacy_recovery")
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
        transcript = saved_transcript(provenance, pipe.cfg.root, source, float(src["offset_s"]), src["video_id"])
        case = pipe.store.get_case(key)
        if not case:
            raise ValueError(f"selected hearing {key} is not in the local store")
        case = {**case, **original["case"], "edit_request": reason.strip(),
                "previous_edit": (original.get("outputs", {}).get("short") or {}).get("edit_plan")}
        from .house import house_dir
        package = house_dir(review).with_name(house_dir(review).name.removesuffix("_house") + "_package")
        # Archived attempts retain their own inputs; the shared case file still
        # lives in the original review root, never another hearing's directory.
        if recovered and review.parent.name == "_superseded":
            package = review.parent.parent / package.name
        case_file = package / "CASE_FILE.md"
        if case_file.is_file():
            case["case_file"] = case_file.read_text(encoding="utf-8")
        pkg = copy.deepcopy(original["packaging"])
        if not pkg.get("short_title") and not recovered:
            raise ValueError("saved Short title is missing; repair will not invent a replacement")
        # Every attempt is a new revision; a failed repair cannot destroy the
        # last usable cut or somebody's manual edit.
        target_parent = review.parent.parent if recovered and review.parent.name == "_superseded" else review.parent
        target = target_parent / (review.name + "_repair_" + uuid.uuid4().hex[:10])
        target.mkdir()
        request = {"case_key": key, "reason": reason.strip(),
                   "source_manifest": str(manifest_path) if not recovered else None,
                   "source_manifest_sha256": readiness.sha256_file(manifest_path) if not recovered else None,
                   "status": "running"}
        if recovered:
            request.update(source_failed_record=str(review / "FAILED.json"), legacy_recovery=recovered)
        receipt = target / "REPAIR.json"
        receipt.write_text(json.dumps(request, indent=2), encoding="utf-8")
        result = {"workflow": "short_only", "case_key": key, "review_dir": target,
                  "package": pkg, "longform": None, "short": None}
        try:
            cfg = dict(pipe.cfg.require("output.short"))
            crop = render.detect_content_crop(source) if cfg.get("autocrop", True) else None
            pipe._manifest_transcript = {**provenance, **save_transcript_snapshot(transcript, target)}
            pipe._short_banger(source, float(src["offset_s"]), case, key, pkg, target,
                               cfg, crop, crop, transcript, result)
            if not result.get("short"):
                raise ValueError((result.get("short_editor") or {}).get("refusal") or "Short repair produced no cut")
            result["short"]["title"] = pkg["short_title"]
            result["short"]["vertical_thumbnail"] = copy.deepcopy(original.get("outputs", {}).get("short_cover") or {})
            result["vertical_source"] = copy.deepcopy(original.get("outputs", {}).get("vertical_source") or {})
            result["packaging_held"] = {"reason": (
                "Recovered held attempt: title/cover packaging remains pending; this is a review candidate."
                if recovered else "Preserved title and cover: review their fit to the repaired cut before release.")}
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
