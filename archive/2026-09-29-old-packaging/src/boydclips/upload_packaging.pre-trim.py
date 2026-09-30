"""One video, three matched variants; use the reviewed pair as fallback."""
from __future__ import annotations

import json
import hashlib
import os
import shutil
from pathlib import Path

from . import locked_packaging
from .artifacts import require_thumbnail
from .readiness import sha256_file


def desktop() -> Path:
    """Respect Windows Desktop redirection (including OneDrive)."""
    if os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0]))
    return Path.home() / "Desktop"


STEMS = ("A", "B", "C", "short_cover")
CURRENT = "CURRENT-PACKAGING.txt"


def retire_current(folder: Path, keep: dict[str, str] | None = None) -> None:
    """Move the images and CURRENT note of whatever case this folder showed
    last into superseded-packaging/, so another case's A.png never sits beside
    this one's A.jpg. Files already identical to `keep` ({name: sha256}) stay."""
    if not folder.is_dir():
        return
    for old in list(folder.iterdir()):
        slot = old.is_file() and (old.name == CURRENT or old.stem in STEMS
                                  and old.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        if not slot:
            continue
        digest = sha256_file(old)
        if (keep or {}).get(old.name) == digest:
            continue
        backup = folder / "superseded-packaging" / digest[:12] / old.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        if backup.exists():
            old.unlink()
        else:
            old.replace(backup)


def deliver_images(review_dir: Path, case_folder: Path, today_folder: Path,
                   recommended_pair: str | None = None, package_dir: Path | None = None) -> dict:
    """Save and verify all four requested images in both visible destinations.

    Compositor files are PNG; generated ones (cover_gen) are JPEG under 2 MB.
    Each keeps its own extension so a JPEG is never delivered as '.png'.
    package_dir: the case-file package (Nathan 2026-09-29) - its A/B/C.jpg
    replace the old route's A/B/C; the Short cover still comes from review_dir."""
    sources={}
    for stem in STEMS:
        root=package_dir if package_dir is not None and stem in ('A','B','C') else review_dir
        found=[root/f'{stem}{ext}' for ext in ('.jpg','.png') if (root/f'{stem}{ext}').is_file()]
        path=found[0] if found else root/f'{stem}.jpg'
        sources[path.name]=require_thumbnail(path)
    result={}
    for folder in dict.fromkeys([case_folder,today_folder]):
        folder.mkdir(parents=True,exist_ok=True)
        result[str(folder)]=[]
        retire_current(folder, {name: sha256_file(source) for name, source in sources.items()})
        for name,source in sources.items():
            target=folder/name
            digest=sha256_file(source)
            if source.resolve()!=target.resolve():
                staged=target.with_name(target.stem+'.copying'+target.suffix)
                shutil.copy2(source,staged)
                if sha256_file(staged)!=digest:raise IOError(f'Packaging copy mismatch: {target}')
                staged.replace(target)
            if sha256_file(target)!=digest:raise IOError(f'Packaging delivery mismatch: {target}')
            result[str(folder)].append({'path':str(target.resolve()),'sha256':digest})
    if today_folder != case_folder:     # say which case the root images belong to
        (today_folder / CURRENT).write_text("\n".join(
            [f"Default pair: {recommended_pair or 'not chosen'}", f"Case: {case_folder}",
             *(row["path"] for row in result[str(case_folder)])]) + "\n", encoding="utf-8")
    return {'complete':True,'files':result,'recommended_pair':recommended_pair}


def prepare(evidence: dict) -> dict:
    pkg = evidence.get("packaging") or {}
    case_package = evidence.get("case_package")
    if case_package:
        # Case-file route (Nathan 2026-09-29): one title, the package's three
        # looks; readiness already checked them, so the old locked A/B/C is not rebuilt.
        pairs = evidence["pairs"]
        recommended = str(evidence.get("selected_label") or "").upper()
    else:
        pairs = locked_packaging.validate(pkg)
        recommended = pkg["recommended_pair"]
    thumbnails = evidence.get("thumbnails") or {}
    if set(thumbnails) != set("ABC"):
        raise ValueError("upload requires A, B and C thumbnails for the same video")
    selected_label = str(evidence.get("selected_label") or "").upper()
    if selected_label not in pairs:
        raise ValueError("upload requires an approved A, B or C pair")
    if evidence.get("title") and evidence["title"] != pairs[selected_label]["title"]:
        raise ValueError("selected upload title does not match its thumbnail pair")
    if evidence.get("thumbnail") and Path(evidence["thumbnail"]).resolve() != Path(thumbnails[selected_label]).resolve():
        raise ValueError("selected upload thumbnail does not match its title pair")
    folder = desktop() / "BOYD TODAY" / Path(evidence["manifest_path"]).parent.name
    folder.mkdir(parents=True, exist_ok=True)
    variants = []
    delivered = {}
    for label in "ABC":
        source = require_thumbnail(Path(thumbnails[label]))
        target = folder / f"{label}{source.suffix.lower() or '.png'}"
        if source.resolve() != target.resolve():
            shutil.copy2(source, target)
        delivered[label] = str(target)
        variants.append({**pairs[label], "thumbnail": str(source.resolve()),
                         "thumbnail_sha256": sha256_file(source)})
    package_dir = Path(str(case_package["dir"])) if case_package else None
    sources = [Path(evidence["manifest_path"]).with_name(name) for name in ("PACKAGING.txt", "UPLOAD.txt")]
    if package_dir is not None:
        sources += [package_dir / name for name in ("TITLE.txt", "CASE_FILE.md")]
    for source in sources:
        if source.is_file() and source.resolve() != (folder / source.name).resolve():
            shutil.copy2(source, folder / source.name)
    manifest_path=Path(evidence['manifest_path'])
    manifest=json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.is_file() else {}
    if ((manifest.get('outputs') or {}).get('short') or manifest_path.with_name('short_cover.png').is_file()
            or manifest_path.with_name('short_cover.jpg').is_file()):
        deliver_images(manifest_path.parent,folder,desktop()/'BOYD TODAY',recommended,package_dir)
    signature = hashlib.sha256(json.dumps(variants, sort_keys=True).encode()).hexdigest()
    return {"packaging": pkg, "variants": variants, "signature": signature, "desktop_case_folder": str(folder),
            "delivered": delivered,
            "video_count": 1, "recommended_pair": recommended,
            "selected_label": selected_label, "pairs": pairs,
            "selected_pair": next(variant for variant in variants if variant["label"] == selected_label)}


def apply(publisher, remote_id: str, prepared: dict) -> dict:
    """Never upload in this step. A supported adapter must verify a native paired test."""
    method = getattr(publisher, "test_and_compare", None)
    receipt = method(remote_id, prepared["variants"]) if method else {
        "status": "unavailable", "reason": "This upload adapter has no native paired-test capability."}
    status = receipt.get("status")
    if status == "running":
        if (receipt.get("video_id") != remote_id or receipt.get("verified") is not True
                or receipt.get("labels") != ["A", "B", "C"]
                or receipt.get("matched_pairs") is not True):
            raise ValueError("Test & Compare receipt did not verify A/B/C on the same video")
    elif status != "unavailable":
        raise RuntimeError("Test & Compare failed or is unverified; retain the uploaded video ID")
    else:
        selected = prepared["selected_label"]
        delivered = prepared.get("delivered") or {}
        receipt = {**receipt, "video_id": remote_id, "status": f"fallback_{selected}",
                   "pair": selected, "saved": [delivered.get(label) or
                                               str(Path(prepared["desktop_case_folder"]) / f"{label}.png")
                                               for label in "ABC" if label != selected]}
    receipt["signature"] = prepared["signature"]
    path = Path(prepared["desktop_case_folder"]) / "UPLOAD-RESULT.json"
    path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    return receipt
