"""Content identity for resumable house video chunks, without importing the renderer.

The memo avoids rereading unchanged large source/cache files. File identity,
size, modification time and change time must all match before a digest is reused.
Missing optional tiles are inputs too: adding one changes the identity.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

VERSION = 1


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    class _BasicInfo(ctypes.Structure):
        _fields_ = [(name, ctypes.c_longlong) for name in
                    ("creation", "access", "write", "change")] + [("attributes", wintypes.DWORD)]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                   ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                   ctypes.c_void_p, wintypes.DWORD]
    _kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def _change_time(path: Path, fallback: int) -> int:
    if os.name != "nt":
        return fallback
    # Python's Windows st_ctime is creation time. NTFS ChangeTime also catches
    # same-size in-place edits whose modification time was deliberately restored.
    handle = _kernel.CreateFileW(str(path), 0x80, 7, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = _BasicInfo()
        if not _kernel.GetFileInformationByHandleEx(handle, 0, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        return info.change
    finally:
        _kernel.CloseHandle(handle)


def _stat(path: Path) -> list[int]:
    s = path.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, _change_time(path, s.st_ctime_ns)]


def content_identity(required, optional, settings, memo_path: Path) -> str:
    try:
        old = json.loads(memo_path.read_text(encoding="utf-8"))
        prior = old.get("files", {}) if old.get("version") == VERSION else {}
        if not isinstance(prior, dict):
            prior = {}
    except (OSError, ValueError, AttributeError):
        prior = {}
    memo = {}
    h = hashlib.sha256(json.dumps({"version": VERSION, "settings": settings},
                                  sort_keys=True, separators=(",", ":")).encode())
    required = {str(Path(p).resolve()) for p in required}
    paths = required | {str(Path(p).resolve()) for p in optional}
    for name in sorted(paths):
        path = Path(name)
        try:
            stat = _stat(path)
        except FileNotFoundError:
            if name in required:
                raise
            h.update(json.dumps([name, "missing"]).encode())
            continue
        record = prior.get(name)
        if (not isinstance(record, dict) or record.get("stat") != stat or
                not isinstance(record.get("sha256"), str) or len(record["sha256"]) != 64):
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if _stat(path) != stat:
                raise OSError(f"chunk input changed while hashing: {path}")
            record = {"stat": stat, "sha256": digest}
        memo[name] = record
        h.update(json.dumps([name, record["sha256"]], separators=(",", ":")).encode())
    tmp = memo_path.with_name(memo_path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"version": VERSION, "files": memo}, separators=(",", ":")), encoding="utf-8")
    tmp.replace(memo_path)
    return h.hexdigest()
