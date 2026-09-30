"""Immutable review-bundle checks used before approval and publication."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .artifacts import require_file, require_thumbnail
from .metadata import has_case_specific_tag

# Bundles from routes removed 2026-09-29 (Producer Brain, the V2/legacy Short
# editors, the wording-only thumbnail experiment) are refused by name: rebuild
# them on the current route rather than validate them against deleted code.
LEGACY_ROUTE = "built by a route removed 2026-09-29 ({what}); rebuild it on the current route"

# The rejected local compositor's cover layout name (packaging_art.COVER_LAYOUT),
# kept as a string so readiness does not import the compositor. Its records
# still validate technically; publish refuses compositor A/B/C (see
# _require_publishable_thumbnails).
LEGACY_COVER_LAYOUT = "moore_large_faces_white_red_v1"


class ReadinessError(RuntimeError):
    """A review bundle is incomplete, stale, invalid, or unapproved."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_manual_release(packet_path: Path) -> dict[str, Any]:
    """Check already-selected files for a manual Studio release, without production.

    A release packet records the operator's existing selection and metadata.
    This read-only check neither performs editorial review nor grants approval,
    and deliberately has no dependency on a Short or unselected test arms.
    """
    packet_path = Path(packet_path).resolve()
    data = _read(packet_path)
    for key in ("case_key", "title", "description"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ReadinessError(f"release packet needs {key}")
    if len(data["title"]) > 100 or len(data["description"]) > 5000:
        raise ReadinessError("release metadata exceeds YouTube text limits")
    if data.get("audience") != "not_made_for_kids":
        raise ReadinessError("release audience must be not_made_for_kids")
    assets: dict[str, Any] = {}
    for kind in ("video", "thumbnail"):
        asset = data.get(kind)
        if not isinstance(asset, dict) or not asset.get("path") or not asset.get("sha256"):
            raise ReadinessError(f"release packet needs exact {kind} path and hash")
        path = Path(asset["path"])
        if not path.is_absolute():
            path = packet_path.parent / path
        path = path.resolve()
        if sha256_file(path) != asset["sha256"]:
            raise ReadinessError(f"selected {kind} hash changed")
        assets[kind] = {"path": str(path), "sha256": asset["sha256"]}
    if data["thumbnail"].get("status") != "accepted":
        raise ReadinessError("release packet does not identify an accepted thumbnail")
    try:
        require_thumbnail(Path(assets["thumbnail"]["path"]))
    except RuntimeError as exc:
        raise ReadinessError(str(exc)) from exc
    assets["video"]["probe"] = probe_video(Path(assets["video"]["path"]))
    return {
        "status": "local_files_verified", "case_key": data["case_key"],
        **assets, "title": data["title"], "description": data["description"],
        "tags": data.get("tags") or [], "audience": data["audience"],
        "schedule": data.get("schedule"), "recorded_platform_id": data.get("youtube_video_id"),
        "scope": "manual Studio release of selected long-form and thumbnail only",
        "note": "File integrity and media probe only. Existing editorial review and user release authorization are still required. No model calls, rendering, approval, upload or scheduling performed.",
    }


def _configured_model(key: str) -> str:
    """The model this project is actually configured to use.

    These checks used to compare against the literal string "gpt-5.6-sol". That
    named a brain this PC can no longer reach (2026-09-16: `codex login` answers
    "ChatGPT login is disabled", and the configured provider rejects the model
    name with "The supported API model names are deepseek-flash,
    deepseek-v4-pro"), so every bundle was unready no matter what it contained.

    The rule these checks enforce is not "the string Sol" — it is "the artifact
    was produced by the model this project is configured to use, and no stage
    quietly substituted another one". A manifest naming anything else still
    refuses, which is the part that matters.
    """
    from .config import load_config

    return str(load_config().require(key))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with require_file(path).open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except (OSError, RuntimeError) as exc:
        raise ReadinessError(str(exc)) from exc
    return digest.hexdigest()


def _read(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(require_file(path).read_text(encoding="utf-8"))
    except (OSError, RuntimeError, json.JSONDecodeError) as exc:
        raise ReadinessError(f"manifest is not readable JSON: {path}") from exc
    if not isinstance(data, dict):
        raise ReadinessError("manifest root must be an object")
    return data


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=path.name + ".",
        suffix=".tmp", delete=False,
    )
    tmp = Path(handle.name)
    try:
        with handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _outputs(data: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any], dict[str, Any]]:
    outputs = data.get("outputs") or {}
    raw_longform = outputs.get("longform")
    short = outputs.get("short") or {}
    thumbnail = outputs.get("thumbnail") or {}
    if not (isinstance(short, dict) and short and isinstance(thumbnail, dict) and thumbnail):
        raise ReadinessError("bundle requires Short and thumbnail outputs")
    if raw_longform in (None, {}):
        vertical = _vertical_source(data)
        if not (isinstance(vertical, dict) and vertical.get("file_path")):
            raise ReadinessError("short-only bundle requires a vertical_source output")
        longform = None
    elif not isinstance(raw_longform, dict) or not raw_longform:
        raise ReadinessError("long-form output must be a non-empty object")
    else:
        longform = raw_longform
    return longform, short, thumbnail


def _vertical_source(data: dict[str, Any]) -> dict[str, Any]:
    vertical = ((data.get("outputs") or {}).get("vertical_source") or {})
    return vertical if isinstance(vertical, dict) else {}


def _require_vertical_source(data: dict[str, Any], *, probe: bool = False) -> dict[str, Any]:
    """Validate the manual-recut source required by the short-only route."""
    vertical = _vertical_source(data)
    path_text = str(vertical.get("file_path") or "")
    if not path_text:
        raise ReadinessError("short-only bundle requires a vertical_source output")
    path = Path(path_text)
    try:
        require_file(path)
    except RuntimeError as exc:
        raise ReadinessError(f"vertical_source is missing: {path}") from exc
    recorded = str(vertical.get("sha256") or "")
    if recorded and sha256_file(path) != recorded:
        raise ReadinessError("vertical_source hash changed after production")
    if probe:
        info = probe_video(path)
        video = info.get("video") or {}
        try:
            width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        except (TypeError, ValueError) as exc:
            raise ReadinessError("vertical_source has no usable video dimensions") from exc
        if width and height and height <= width:
            raise ReadinessError("vertical_source must be a vertical video")
    return vertical


def stamp_manifest(manifest_path: Path) -> dict[str, Any]:
    """Record hashes for exact artifacts without approving the bundle."""
    manifest_path = Path(manifest_path)
    data = _read(manifest_path)
    longform, short, thumbnail = _outputs(data)
    candidates = thumbnail.get("candidates") or {}
    vertical = _vertical_source(data)
    artifacts: dict[str, Any] = {}
    if longform is not None:
        artifacts["longform"] = {
            "path": str(Path(longform["file_path"]).resolve()),
            "sha256": sha256_file(Path(longform["file_path"])),
        }
    artifacts["short"] = {
        "path": str(Path(short["file_path"]).resolve()),
        "sha256": sha256_file(Path(short["file_path"])),
    }
    artifacts["thumbnails"] = {
        str(label): {"path": str(Path(path).resolve()), "sha256": sha256_file(Path(path))}
        for label, path in sorted(candidates.items())
    }
    if vertical.get("file_path"):
        artifacts["vertical_source"] = {
            "path": str(Path(str(vertical["file_path"])).resolve()),
            "sha256": sha256_file(Path(str(vertical["file_path"]))),
        }
    integrity = {
        "algorithm": "sha256",
        "artifacts": artifacts,
        "stamped_at": _now(),
    }
    data["integrity"] = integrity
    _write(manifest_path, data)
    return data


def probe_video(path: Path) -> dict[str, Any]:
    try:
        path = require_file(path)
    except RuntimeError as exc:
        raise ReadinessError(str(exc)) from exc
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,codec_name,width,height,sample_rate",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=45,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReadinessError(f"video probe could not run for {path}: {exc}") from exc
    if proc.returncode != 0:
        raise ReadinessError(f"video is not decodable by ffprobe: {path}")
    try:
        raw = json.loads(proc.stdout)
        streams = raw.get("streams") or []
        video = next(stream for stream in streams if stream.get("codec_type") == "video")
        audio = next(stream for stream in streams if stream.get("codec_type") == "audio")
        duration = float((raw.get("format") or {}).get("duration") or 0)
    except (ValueError, TypeError, StopIteration, json.JSONDecodeError) as exc:
        raise ReadinessError(f"video is not decodable with video and audio streams: {path}") from exc
    if duration <= 0:
        raise ReadinessError(f"video has no positive duration: {path}")
    return {"duration_s": duration, "video": video, "audio": audio}


def _case_key(longform: dict[str, Any] | None, short: dict[str, Any]) -> str:
    short_id = str(short.get("clip_id") or "")
    if not short_id.endswith(":short"):
        raise ReadinessError("Short clip id must end in :short")
    case_key = short_id.removesuffix(":short")
    if not case_key:
        raise ReadinessError("Short clip id is missing its case key")
    if longform is not None:
        long_id = str(longform.get("clip_id") or "")
        if not long_id.endswith(":longform"):
            raise ReadinessError("long-form clip id must end in :longform")
        if long_id.removesuffix(":longform") != case_key:
            raise ReadinessError("long-form and Short clip ids belong to different cases")
    if str(short.get("source_case_key") or "") != case_key:
        raise ReadinessError("Short source_case_key does not match its case")
    return case_key


def _require_qc(data: dict[str, Any]) -> None:
    blockers = (data.get("editorial_review") or {}).get("blockers") or []
    if blockers:
        raise ReadinessError("editorial review has unresolved blockers: " + "; ".join(map(str, blockers)))
    want_model = _configured_model("analysis.model")
    got_model = str((data.get("models") or {}).get("analysis_model") or "")
    if got_model != want_model:
        raise ReadinessError(
            f"production reasoning model is {got_model or 'unrecorded'}, "
            f"but this project is configured for {want_model}"
        )
    if not bool((data.get("safety") or {}).get("safety_pass")):
        raise ReadinessError("safety gate did not pass")
    if not bool((data.get("packaging") or {}).get("hook_verified")):
        raise ReadinessError("packaging hook is not transcript-verified")
    short_editor = data.get("short_editor") or {}
    if not bool(short_editor.get("ok")):
        raise ReadinessError("Short editor did not pass")
    if short_editor.get("producer_brain_source"):
        raise ReadinessError(LEGACY_ROUTE.format(what="Producer Brain Short plan"))
    render_qc = short_editor.get("render_qc") or []
    if not render_qc or any(not bool(check.get("ok")) for check in render_qc):
        raise ReadinessError("Short render QC did not pass")
    visual_qc = short_editor.get("visual_qc") or {}
    if not bool(visual_qc.get("ok")):
        raise ReadinessError("Short visual QC did not pass")
    if any(not bool(check.get("ok")) for check in visual_qc.get("checks") or []):
        raise ReadinessError("Short visual QC contains a failed check")
    # spec §4 (2026-09-28): the ONE Short validator the render QC also runs.
    from .short_validator import problems as short_problems
    short_out = (data.get("outputs") or {}).get("short") or {}
    failed = short_problems((short_editor.get("validator") or {}).get("evidence"), short_out.get("duration_s"))
    if failed:
        raise ReadinessError("Short validator: " + "; ".join(failed))


def _thumbnail_mode(data: dict[str, Any]) -> str:
    """`outputs.thumbnail.mode` without demanding a complete output block."""
    thumbnail = (data.get("outputs") or {}).get("thumbnail") or {}
    if not isinstance(thumbnail, dict):
        return ""
    return str(thumbnail.get("mode") or "")


def _require_candidates(thumbnail: dict[str, Any]) -> dict[str, str]:
    mode = str(thumbnail.get("mode") or "")
    from . import cover_gen, locked_packaging
    if mode == cover_gen.MODE:
        return _require_generated_candidates(thumbnail)
    if mode == locked_packaging.VERSION:
        paths = thumbnail.get("candidates") or {}
        variants = thumbnail.get("variants") or {}
        if thumbnail.get("complete") is not True or set(paths) != set("ABC") or set(variants) != set("ABC"):
            raise ReadinessError("locked packaging requires three completed thumbnail layouts")
        resolved = {}
        for label in "ABC":
            path = require_thumbnail(Path(paths[label])).resolve()
            if variants[label].get("layout") != locked_packaging.LAYOUTS[label]:
                raise ReadinessError(f"thumbnail {label} has the wrong locked layout")
            geometry=variants[label].get('geometry') or {}
            # Nathan 2026-09-28, asked directly: "A only". B and C carry no arrow.
            if label == 'A' and not geometry.get('arrow_on_defendant'):
                raise ReadinessError('thumbnail A requires the defendant arrow')
            if label in ('B', 'C') and geometry.get('arrow_on_defendant'):
                raise ReadinessError(f'thumbnail {label} must not carry an arrow (the arrow is A only)')
            if label=='C' and not geometry.get('banner_only'):
                raise ReadinessError('thumbnail C requires the short top banner')
            if variants[label].get("sha256") != sha256_file(path):
                raise ReadinessError(f"thumbnail {label} changed after rendering")
            resolved[label] = str(path)
        if len(set(resolved.values())) != 3 or len({sha256_file(Path(p)) for p in resolved.values()}) != 3:
            raise ReadinessError("A/B/C must be three different images, never duplicate files")
        return resolved
    if mode == "direct_gen":
        if thumbnail.get("complete") is not True:
            raise ReadinessError("thumbnail output is not a complete direct A/B/C session")
        want_model = _configured_model("packaging.thumbnail.direct.model")
        got_model = str(thumbnail.get("model") or "")
        if got_model != want_model:
            raise ReadinessError(
                f"thumbnail session was orchestrated by {got_model or 'an unrecorded model'}, "
                f"but this project is configured for {want_model}"
            )
        candidates = thumbnail.get("candidates") or {}
        if set(candidates) != {"A", "B", "C"}:
            raise ReadinessError("direct thumbnail bundle requires A, B and C candidates")
        resolved: dict[str, str] = {}
        for label in "ABC":
            try:
                path = require_thumbnail(Path(candidates[label])).resolve()
            except RuntimeError as exc:
                raise ReadinessError(str(exc)) from exc
            resolved[label] = str(path)
        return resolved

    if mode == "thumbnail_text_only":
        raise ReadinessError(LEGACY_ROUTE.format(what="wording-only thumbnail experiment"))

    # Local compositor (`packaging.thumbnail.mode: legacy`). It produces ONE
    # finished image from the video itself and no A/B/C generated candidates —
    # the three concepts exist only as text in packaging.packaging_pairs. That
    # is a smaller deliverable than the direct session, so it is reported under
    # its own label rather than passed off as A/B/C: validate_candidate_bundle
    # returns it with a note, and approve_manifest refuses to bind approval to
    # it because there is no concept to select.
    path = require_thumbnail(Path(str(thumbnail.get("file_path") or "")))
    return {"L": str(path.resolve())}


def _require_generated_candidates(thumbnail: dict[str, Any]) -> dict[str, str]:
    """Generated-from-frames A/B/C (cover_gen).

    PENDING is not a failure: the package must be complete and unchanged
    (prompts, frames, style refs, hashes, the arrow-on-A-only plan) and it
    returns no candidates. GENERATED must carry valid receipts for every image.
    The human visual review is NOT checked here - it belongs to approval and
    publish (_require_publishable_thumbnails)."""
    from . import cover_gen
    try:
        if thumbnail.get("generation_status") == cover_gen.PENDING:
            if thumbnail.get("candidates"):
                raise ReadinessError("a pending thumbnail set cannot carry candidates")
            record = cover_gen.check_pending(thumbnail.get("pending_path") or "",
                                             thumbnail.get("pending_sha256"))
            steps = {row["step"] for row in record["plan"]}
            if not {"A_base", "B", "C", "A"} <= steps:
                raise ReadinessError("the pending generation package lacks the A/B/C steps")
            variants = thumbnail.get("variants") or {}
            for label in "ABC":
                if record["copy"][label]["text"] != (variants.get(label) or {}).get("thumbnail_text"):
                    raise ReadinessError(f"pending thumbnail {label} copy differs from the generation package")
            return {}
        return cover_gen.verify_landscape(thumbnail)
    except cover_gen.CoverGenError as exc:
        raise ReadinessError(str(exc)) from exc


def _require_publishable_thumbnails(data: dict[str, Any]) -> None:
    """Approval and publish: generated AND human-reviewed thumbnails only.

    Moved here from candidate readiness (2026-09-28): the daily run always stops
    at "generation pending", so requiring a passed review there meant no daily
    bundle could ever be ready, while publish must still refuse without it."""
    from . import cover_gen, locked_packaging
    outputs = data.get("outputs") or {}
    thumbnail = outputs.get("thumbnail") or {}
    mode = str(thumbnail.get("mode") or "") if isinstance(thumbnail, dict) else ""
    block = case_package_block(data)
    if block is not None:
        # Case-file package (Nathan 2026-09-29): its images, reviewed; the old
        # route's pending/compositor refusals do not apply to it.
        candidates, _pairs = _require_case_package(data, require_images=True)
        _require_case_package_review(block, candidates)
    elif mode == cover_gen.MODE:
        if thumbnail.get("generation_status") != cover_gen.GENERATED:
            raise ReadinessError(
                "thumbnails are pending generation - nothing has been generated yet ("
                + str(thumbnail.get("approve_command") or "boyd thumbs ... --approve")
                + "); approval and publish need generated, reviewed thumbnails")
        try:
            current = cover_gen.verify_landscape(thumbnail)
            cover_gen.verify_review(thumbnail.get("visual_review"), current)
        except cover_gen.CoverGenError as exc:
            raise ReadinessError(str(exc)) from exc
    elif mode == locked_packaging.VERSION:
        raise ReadinessError(
            "A/B/C are local-compositor renders, rejected 2026-09-24 ('you ruined those short "
            "thumbnails'); approval and publish need generated, reviewed thumbnails")
    _require_cover_review(outputs.get("short") or {})


def _require_cover_review(short: dict[str, Any]) -> None:
    """The Short cover's full-size and phone-size review (approval/publish time)."""
    if not short.get("vertical_thumbnail_required"):
        return
    from . import cover_gen
    vertical = short.get("vertical_thumbnail") or {}
    if vertical.get("mode") == cover_gen.MODE:
        if vertical.get("generation_status") != cover_gen.GENERATED:
            raise ReadinessError(
                "the Short cover is pending generation; approval and publish need a generated, "
                "reviewed cover")
        try:
            cover_gen.verify_cover(vertical, Path(short["file_path"]) if short.get("file_path") else None)
            cover_gen.verify_review(vertical.get("visual_review"), {"cover": vertical["file_path"]})
        except cover_gen.CoverGenError as exc:
            raise ReadinessError(str(exc)) from exc
        return
    review = vertical.get("visual_review") or {}
    if review.get("full_size") != "passed" or review.get("phone_size") != "passed":
        raise ReadinessError("Short vertical thumbnail needs full-size and phone-size visual review")


# The case-file package (tools/package_case.py, spec/SPEC.md section 5). Nathan
# 2026-09-29 asked for the posting gate to use "the one that works best": when a
# manifest carries a successful case_package, approval and publish take the
# long-form title and the A/B/C thumbnails from <package dir>/TITLE.txt and
# A.jpg, B.jpg, C.jpg (one title, three looks for Test & Compare) and the old
# locked A/B/C route is not consulted. Manifests without one keep the old route.
CASE_PACKAGE_MODE = "case-file-package-2026-09-29"
CASE_PACKAGE_FILES = ("A.jpg", "B.jpg", "C.jpg", "TITLE.txt")


def case_package_block(data: dict[str, Any]) -> dict[str, Any] | None:
    """The manifest's case_package when the case-file method succeeded, else None."""
    block = data.get("case_package")
    if isinstance(block, dict) and not block.get("error") and block.get("title") and block.get("dir"):
        return block
    return None


def _case_package_approve_hint(block: dict[str, Any]) -> str:
    review = block.get("review_dir") or str(Path(str(block["dir"])).with_name(
        Path(str(block["dir"])).name.removesuffix("_package")))
    return f'boyd package "{review}" --approve'


def _require_case_package(data: dict[str, Any], *, require_images: bool = True,
                          ) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """Candidates {A,B,C: path} and pairs {A,B,C: {title, thumbnail_text}} from the
    case-file package, with the standing text rules re-checked here: profanity
    censored, no defendant name, a YouTube-length title. require_images=False
    (the candidate stage, before `boyd package --approve`) returns no candidates
    while nothing is generated; approval and publish always need all four files."""
    import re
    from .censor import censor
    from .locked_packaging import _name_terms
    block = case_package_block(data)
    if block is None:
        raise ReadinessError("manifest has no successful case-file package")
    title = " ".join(str(block.get("title") or "").split())
    thumb = " ".join(str(block.get("thumb_text") or "").split())
    if not title or not thumb:
        raise ReadinessError("case-file package needs a title and thumbnail words")
    if len(title) > 100:
        raise ReadinessError("case-file package title exceeds YouTube's 100 characters")
    for key, text in (("title", title), ("thumbnail words", thumb)):
        if censor(text) != text:
            raise ReadinessError(f"case-file package {key} carries uncensored profanity")
        for term in _name_terms(data.get("case") or {}):
            if re.search(rf"\b{re.escape(term)}\b", text, re.I):
                raise ReadinessError(f"case-file package {key} uses the defendant's name")
    folder = Path(str(block["dir"]))
    missing = [name for name in CASE_PACKAGE_FILES if not (folder / name).is_file()]
    # three angles (2026-09-29): each slot is its own title + words; older packages share one
    slots = block.get("slots") or {}
    pairs = {label: {"label": label,
                     "title": " ".join(str((slots.get(label) or {}).get("title") or title).split()),
                     "thumbnail_text": " ".join(str((slots.get(label) or {}).get("thumb_text") or thumb).split())}
             for label in "ABC"}
    for label, pair in pairs.items():
        if len(pair["title"]) > 100:
            raise ReadinessError(f"case-file package {label} title exceeds YouTube's 100 characters")
        for key in ("title", "thumbnail_text"):
            if censor(pair[key]) != pair[key]:
                raise ReadinessError(f"case-file package {label} {key} carries uncensored profanity")
            for term in _name_terms(data.get("case") or {}):
                if re.search(rf"\b{re.escape(term)}\b", pair[key], re.I):
                    raise ReadinessError(f"case-file package {label} {key} uses the defendant's name")
    if missing:
        if not require_images and {"A.jpg", "B.jpg", "C.jpg"} <= set(missing):
            return {}, pairs
        raise ReadinessError(
            f"case-file package is missing {', '.join(missing)} in {folder}: run "
            f"{_case_package_approve_hint(block)} (spends image credits, needs Nathan's OK)")
    on_disk = " ".join((folder / "TITLE.txt").read_text(encoding="utf-8").split())
    if on_disk != title:
        raise ReadinessError(f"{folder / 'TITLE.txt'} does not match the manifest's case-file title")
    candidates: dict[str, str] = {}
    for label in "ABC":
        try:
            candidates[label] = str(require_thumbnail(folder / f"{label}.jpg").resolve())
        except RuntimeError as exc:
            raise ReadinessError(str(exc)) from exc
    if len({sha256_file(Path(p)) for p in candidates.values()}) != 3:
        raise ReadinessError("A/B/C must be three different images, never duplicate files")
    return candidates, pairs


def _require_case_package_review(block: dict[str, Any], candidates: dict[str, str]) -> None:
    """Nathan's full-size and phone-size look at each package image, bound to its bytes."""
    items = (block.get("visual_review") or {}).get("items") or {}
    for label, path in candidates.items():
        item = items.get(label) or {}
        if item.get("full_size") != "passed" or item.get("phone_size") != "passed":
            raise ReadinessError(
                f"case-file thumbnail {label} needs Nathan's full-size and phone-size review "
                "(boyd thumbs --manifest ... --reviewed)")
        if item.get("sha256") != sha256_file(Path(path)):
            raise ReadinessError(f"case-file thumbnail {label} changed after its visual review")


def record_case_package_review(manifest_path: Path, *, reviewer: str = "Nathan") -> dict[str, Any]:
    """`boyd thumbs --reviewed` for the case-file package: record the look at
    the generated A/B/C, bound to their hashes. Refuses while any is missing."""
    manifest_path = Path(manifest_path)
    data = _read(manifest_path)
    candidates, _pairs = _require_case_package(data, require_images=True)
    review = {"reviewer": reviewer, "reviewed_at": _now(),
              "items": {label: {"path": path, "sha256": sha256_file(Path(path)),
                                "full_size": "passed", "phone_size": "passed"}
                        for label, path in candidates.items()}}
    data["case_package"]["visual_review"] = review
    _write(manifest_path, data)
    return review


def _thumbnails_and_pairs(data: dict[str, Any], thumbnail: dict[str, Any], *,
                          require_images: bool) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """The one switch between routes: the case-file package wins when present."""
    if case_package_block(data) is not None:
        return _require_case_package(data, require_images=require_images)
    return _require_candidates(thumbnail), _require_packaging_pairs(data)


def _require_packaging_pairs(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    packaging = data.get("packaging") or {}
    thumbnail_mode = _thumbnail_mode(data)
    from . import locked_packaging
    if packaging.get("packaging_mode") == locked_packaging.VERSION:
        try:
            pairs = locked_packaging.validate(packaging)
        except ValueError as exc:
            raise ReadinessError(str(exc)) from exc
        # validate() still rebuilds older title versions; a package is only
        # postable on the current prompt and with every pair past the click check.
        if packaging.get("title_source") != locked_packaging.TITLE_VERSION:
            raise ReadinessError(f"stale copy - rebuild (title_source {packaging.get('title_source')}, "
                                 f"current {locked_packaging.TITLE_VERSION})")
        weak = (packaging.get("click_check") or {}).get("weak")
        if weak:
            raise ReadinessError(f"click check scored {', '.join(weak)} under the minimum - rewrite the copy")
        thumbnail = _outputs(data)[2]
        from . import cover_gen
        if thumbnail_mode not in (locked_packaging.VERSION, cover_gen.MODE):
            raise ReadinessError("locked packaging cannot use an old or wording-only thumbnail layout")
        _require_candidates(thumbnail)
        fields = ("title", "thumbnail_text", "thumbnail_yellow", "thumbnail_yellow_words")
        if thumbnail_mode == locked_packaging.VERSION:
            fields += ("layout",)
        for label, pair in pairs.items():
            record = (thumbnail.get("variants") or {}).get(label) or {}
            for field in fields:
                if record.get(field) != pair[field]:
                    raise ReadinessError(f"thumbnail {label} does not match its locked {field}")
        return pairs
    if packaging.get("producer_brain"):
        raise ReadinessError(LEGACY_ROUTE.format(what="Producer Brain packaging"))
    rows = packaging.get("packaging_pairs") or []
    if not isinstance(rows, list) or len(rows) != 3:
        raise ReadinessError("packaging requires exactly three A/B/C title-thumbnail pairs")
    pairs = {str(row.get("label") or ""): row for row in rows if isinstance(row, dict)}
    if set(pairs) != {"A", "B", "C"}:
        raise ReadinessError("packaging requires exactly three A/B/C title-thumbnail pairs")
    titles = [" ".join(str(pairs[label].get("title") or "").lower().split()) for label in "ABC"]
    if any(not title for title in titles):
        raise ReadinessError("A/B/C titles must be present and genuinely distinct")
    if len(set(titles)) != 3:
        raise ReadinessError("A/B/C titles must be present and genuinely distinct")
    short_title = " ".join(str(packaging.get("short_title") or "").split())
    if not 50 <= len(short_title) <= 70:
        raise ReadinessError("Short title must be a complete 50-70 character title")
    if short_title.lower() in titles:
        raise ReadinessError("Short title cannot copy a long-form packaging title")
    for label in "ABC":
        reason = " ".join(str(pairs[label].get("reason") or "").lower().split())
        if not reason:
            raise ReadinessError(f"packaging pair {label} is missing its pairing reason")
        for other_label, other_title in zip("ABC", titles):
            if other_label != label and other_title in reason:
                raise ReadinessError(
                    f"packaging pair {label} reason names title {other_label} instead of its own title"
                )
    if not has_case_specific_tag(packaging.get("tags") or []):
        raise ReadinessError("packaging needs at least one supported case-specific tag")
    return pairs


def _verify_integrity(data: dict[str, Any]) -> None:
    longform, short, thumbnail = _outputs(data)
    artifacts = ((data.get("integrity") or {}).get("artifacts") or {})
    expected = {"short": (Path(short["file_path"]), artifacts.get("short") or {})}
    if longform is not None:
        expected["longform"] = (Path(longform["file_path"]), artifacts.get("longform") or {})
    for label, (path, record) in expected.items():
        if str(path.resolve()) != str(record.get("path") or ""):
            raise ReadinessError(f"{label} path does not match manifest integrity record")
        if sha256_file(path) != record.get("sha256"):
            raise ReadinessError(f"{label} hash changed after manifest stamp")
    thumb_records = artifacts.get("thumbnails") or {}
    for label, path in (thumbnail.get("candidates") or {}).items():
        record = thumb_records.get(label) or {}
        if str(Path(path).resolve()) != str(record.get("path") or ""):
            raise ReadinessError(f"thumbnail {label} path does not match integrity record")
        if sha256_file(Path(path)) != record.get("sha256"):
            raise ReadinessError(f"thumbnail {label} hash changed after manifest stamp")
    vertical = _vertical_source(data)
    vertical_record = artifacts.get("vertical_source") or {}
    if longform is None or vertical_record:
        _require_vertical_source(data)
        if not vertical.get("file_path"):
            raise ReadinessError("short-only bundle requires a vertical_source output")
        path = Path(str(vertical["file_path"]))
        if str(path.resolve()) != str(vertical_record.get("path") or ""):
            raise ReadinessError("vertical_source path does not match manifest integrity record")
        if sha256_file(path) != vertical_record.get("sha256"):
            raise ReadinessError("vertical_source hash changed after manifest stamp")


def _bundle_hash(data: dict[str, Any], selected_label: str) -> str:
    longform, short, _thumbnail = _outputs(data)
    artifacts = data["integrity"]["artifacts"]
    payload = {
        "source": data.get("source"),
        "case": data.get("case"),
        "short": {"clip_id": short.get("clip_id"), "source_case_key": short.get("source_case_key"),
                  "sha256": artifacts["short"]["sha256"]},
        "thumbnail": {"label": selected_label,
                      "sha256": artifacts["thumbnails"][selected_label]["sha256"]},
        "packaging": data.get("packaging"),
        "short_editor": data.get("short_editor"),
    }
    if longform is not None:
        payload["longform"] = {
            "clip_id": longform.get("clip_id"),
            "sha256": artifacts["longform"]["sha256"],
        }
    from . import locked_packaging
    if (data.get("packaging") or {}).get("packaging_mode") == locked_packaging.VERSION:
        payload["test_thumbnails"] = {
            label: artifacts["thumbnails"][label]["sha256"] for label in "ABC"}
    block = case_package_block(data)
    if block is not None:
        # The case-file title and all three Test & Compare images are part of
        # what was approved (Nathan 2026-09-29).
        payload["case_package"] = {"title": block.get("title"), "thumb_text": block.get("thumb_text")}
        payload["test_thumbnails"] = {
            label: artifacts["thumbnails"][label]["sha256"] for label in "ABC"}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def approve_manifest(manifest_path: Path, selected_label: str, *, probe: bool = True) -> dict[str, Any]:
    """Select one of a complete A/B/C set and bind approval to exact bytes."""
    manifest_path = Path(manifest_path)
    data = _read(manifest_path)         # verified against the existing stamp, never a fresh one
    longform, short, thumbnail = _outputs(data)
    if longform is None:
        raise ReadinessError("approval requires a long-form output")
    _require_qc(data)
    candidates, pairs = _thumbnails_and_pairs(data, thumbnail, require_images=True)
    _require_publishable_thumbnails(data)
    if case_package_block(data) is not None:
        # The package images are generated after the render stamp (`boyd package
        # --approve`), so approval binds their exact bytes into the integrity
        # record here; the long-form and Short stay verified against the stamp.
        thumbnail["candidates"] = dict(candidates)
        artifacts = (data.get("integrity") or {}).get("artifacts")
        if isinstance(artifacts, dict):
            artifacts["thumbnails"] = {label: {"path": path, "sha256": sha256_file(Path(path))}
                                       for label, path in sorted(candidates.items())}
    selected_label = str(selected_label or "").upper()
    if set(candidates) != {"A", "B", "C"}:
        raise ReadinessError(
            "approval needs a complete direct A/B/C thumbnail set; this bundle has "
            + ", ".join(sorted(candidates))
            + " (legacy compositor output carries no selectable concepts)"
        )
    if selected_label not in candidates:
        raise ReadinessError("thumbnail selection must be A, B or C")
    if probe:
        probe_video(Path(longform["file_path"]))
        probe_video(Path(short["file_path"]))
    _verify_integrity(data)
    case_key = _case_key(longform, short)
    thumbnail["file_path"] = candidates[selected_label]
    thumbnail["selection"] = {"label": selected_label, "selected_at": _now()}
    thumbnail["status"] = "selected"
    data["packaging"]["selection"] = {"label": selected_label, "selected_at": _now()}
    longform["title"] = str(pairs[selected_label]["title"])
    bundle_hash = _bundle_hash(data, selected_label)
    data["status"] = "approved"
    data["review_required"] = False
    data["approval"] = {"case_key": case_key, "bundle_hash": bundle_hash, "approved_at": _now()}
    _write(manifest_path, data)
    return {"case_key": case_key, "bundle_hash": bundle_hash,
            "title": longform["title"],
            "thumbnail": candidates[selected_label], "manifest_path": str(manifest_path.resolve())}


def validate_candidate_bundle(manifest_path: Path, *, probe: bool = True) -> dict[str, Any]:
    """Prove a rendered review candidate is complete without approving it."""
    manifest_path = Path(manifest_path)
    data = _read(manifest_path)
    longform, short, thumbnail = _outputs(data)
    _require_qc(data)
    candidates, _pairs = _thumbnails_and_pairs(data, thumbnail, require_images=False)
    _verify_integrity(data)
    _require_vertical_short_thumbnail(short)
    if probe:
        if longform is not None:
            probe_video(Path(longform["file_path"]))
        probe_video(Path(short["file_path"]))
        if longform is None:
            _require_vertical_source(data, probe=True)
    case_key = _case_key(longform, short)
    notes: list[str] = []
    from . import cover_gen
    block = case_package_block(data)
    if block is not None:
        if not candidates:
            notes.append(
                f"thumbnails: case-file package A/B/C not generated yet - "
                f"{_case_package_approve_hint(block)} (spends image credits). Approval and "
                "publish refuse until A.jpg, B.jpg, C.jpg and TITLE.txt exist and are reviewed")
        elif not (block.get("visual_review") or {}).get("items"):
            notes.append("case-file thumbnails generated; Nathan's full-size and phone-size review is "
                         "still required before approval/publish (boyd thumbs ... --reviewed)")
    elif _thumbnail_mode(data) == cover_gen.MODE:
        if thumbnail.get("generation_status") == cover_gen.PENDING:
            notes.append(
                f"thumbnails: generation PENDING - {thumbnail.get('estimated_images')} image(s) "
                "planned, nothing generated or spent; approve with: "
                f"{thumbnail.get('approve_command')}. Approval and publish refuse until the "
                "thumbnails are generated and reviewed")
        elif not (thumbnail.get("visual_review") or {}).get("items"):
            notes.append("thumbnails generated; Nathan's full-size and phone-size review is still "
                         "required before approval/publish (boyd thumbs ... --reviewed)")
    elif set(candidates) != {"A", "B", "C"}:
        notes.append(
            "thumbnail mode is legacy: one composited image was produced "
            f"({candidates.get('L', 'unknown')}); no A/B/C generated candidates exist"
        )
    return {
        "ready": True,
        "case_key": case_key,
        "manifest_path": str(manifest_path.resolve()),
        "thumbnails": candidates,
        "notes": notes,
    }


def _require_editorial_clearance(short: dict[str, Any]) -> None:
    """A rejected cut must not move toward publishing.

    2026-09-16: the Short rendered for `dAKO7myCd-g:8929` decodes, validates and
    passes `ready: true`, and Nathan rejected the cut. Technical validity and
    editorial approval are different facts, so the publishing path checks the
    editorial field the review workflow writes.
    """
    status = str((short or {}).get("editorial_status") or "").upper()
    if status in ("REJECTED", "NEEDS_USER_REEDIT"):
        note = (short or {}).get("editorial_note") or "no note recorded"
        raise ReadinessError(
            f"the Short cut is editorially {status} ({note}) — a file that decodes "
            "is not an approved edit")


def _require_vertical_short_thumbnail(
    short: dict[str, Any],
) -> None:
    """Candidate-stage checks for the Short cover: technical, not the human look.

    Generated covers (cover_gen): a PENDING cover needs a complete, unchanged
    generation package with a <=4-word cover text bound to this Short; a
    GENERATED cover needs its receipt, no arrow, 9:16 and the minimum size.
    Older local-recipe records need 9:16 at the minimum size (not the
    compositor's exact 1080x1920 - the approved generated covers are 941x1672).
    The full-size/phone-size visual review moved to approval/publish
    (_require_cover_review) on 2026-09-28."""
    if not short.get("vertical_thumbnail_required"):
        return
    from . import cover_gen
    vertical = short.get("vertical_thumbnail") or {}
    short_path = Path(short["file_path"]) if short.get("file_path") else None
    if vertical.get("mode") == cover_gen.MODE:
        try:
            if vertical.get("generation_status") == cover_gen.GENERATED:
                cover_gen.verify_cover(vertical, short_path)
            else:
                cover_gen.verify_pending_cover(vertical, short_path)
        except cover_gen.CoverGenError as exc:
            raise ReadinessError(str(exc)) from exc
        return
    path = Path(vertical.get("file_path") or "")
    if not path.is_file():
        raise ReadinessError("Short package requires a separate 9:16 vertical thumbnail")
    require_thumbnail(path)
    try:
        cover_gen.check_geometry(path, "portrait")
    except cover_gen.CoverGenError as exc:
        raise ReadinessError(f"Short vertical thumbnail: {exc}") from exc
    if vertical.get("sha256") != sha256_file(path):
        raise ReadinessError("Short vertical thumbnail hash changed")
    if vertical.get("short_sha256") != sha256_file(Path(short["file_path"])):
        raise ReadinessError("Short vertical thumbnail is not bound to the current Short")
    want_model = _configured_model("packaging.thumbnail.direct.model")
    fixed_reference = vertical.get('layout') == LEGACY_COVER_LAYOUT and bool(vertical.get('source_faces'))
    if not fixed_reference and vertical.get("direction_model") != want_model:
        raise ReadinessError(
            f"Short vertical thumbnail direction model is "
            f"{vertical.get('direction_model') or 'unrecorded'}, not the configured {want_model}"
        )


def validate_publish_bundle(
    longform: dict[str, Any], short: dict[str, Any], *, store: Any,
) -> dict[str, Any]:
    """Fail before publisher construction unless exact approved bundle is ready."""
    _require_editorial_clearance(short)
    longform = dict(longform or {})
    short = dict(short or {})
    if not longform or not short:
        raise ReadinessError("publication requires both long-form and Short")
    manifest_path = Path(longform["file_path"]).resolve().parent / "manifest.json"
    data = _read(manifest_path)
    saved_longform, saved_short, thumbnail = _outputs(data)
    if saved_longform is None:
        raise ReadinessError("publication requires a long-form output")
    if Path(saved_longform["file_path"]).resolve() != Path(longform["file_path"]).resolve():
        raise ReadinessError("requested long-form does not match manifest")
    if Path(saved_short["file_path"]).resolve() != Path(short["file_path"]).resolve():
        raise ReadinessError("requested Short does not match manifest")
    if str(saved_longform.get("clip_id")) != str(longform.get("clip_id")):
        raise ReadinessError("requested long-form clip id does not match manifest")
    if str(saved_short.get("clip_id")) != str(short.get("clip_id")):
        raise ReadinessError("requested Short clip id does not match manifest")
    _require_qc(data)
    candidates, pairs = _thumbnails_and_pairs(data, thumbnail, require_images=True)
    _require_publishable_thumbnails(data)
    block = case_package_block(data)
    if block is not None and {k: str(Path(v).resolve()) for k, v in (thumbnail.get("candidates") or {}).items()} \
            != candidates:
        raise ReadinessError("case-file thumbnails are not the ones bound at approval; re-approve")
    selection = thumbnail.get("selection") or {}
    selected_label = str(selection.get("label") or "")
    package_selection = (data.get("packaging") or {}).get("selection") or {}
    if data.get("status") != "approved" or data.get("review_required") is not False:
        raise ReadinessError("manifest is not approved")
    if selected_label not in candidates or thumbnail.get("file_path") != candidates.get(selected_label):
        raise ReadinessError("manifest has no valid selected thumbnail")
    if package_selection.get("label") != selected_label:
        raise ReadinessError("title and thumbnail are not selected as one packaging pair")
    if saved_longform.get("title") != pairs[selected_label].get("title"):
        raise ReadinessError("selected long-form title does not match packaging pair")
    _verify_integrity(data)
    probe_video(Path(longform["file_path"]))
    probe_video(Path(short["file_path"]))
    case_key = _case_key(saved_longform, saved_short)
    bundle_hash = _bundle_hash(data, selected_label)
    if bundle_hash != (data.get("approval") or {}).get("bundle_hash"):
        raise ReadinessError("approved bundle metadata changed")
    if store.decision_for_artifact(case_key, bundle_hash) != "approved":
        raise ReadinessError("approval ledger does not match this artifact bundle")
    return {"case_key": case_key, "bundle_hash": bundle_hash,
            "title": str(saved_longform["title"]),
            "thumbnail": candidates[selected_label], "manifest_path": str(manifest_path),
            "packaging": data.get("packaging"), "thumbnails": candidates,
            "selected_label": selected_label,
            # Case-file route (2026-09-29): upload_packaging takes these pairs
            # instead of rebuilding the old locked A/B/C.
            "case_package": block, "pairs": pairs}
