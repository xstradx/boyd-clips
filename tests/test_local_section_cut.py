"""download_section: stream copy (no re-encode), exact-window cache key,
sidecar with the measured t0, validation before reuse, a height floor that
falls through to the next client. The yt-dlp path is exercised with a stand-in
that writes real files, so nothing here touches the network."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from boydclips import render

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="ffmpeg not on PATH")

REAL_RUN = subprocess.run


def _synthetic(path, seconds=12.0, size="1280x720", gop=60):
    """A moving test pattern (every frame distinct) with a tone; GOP of 2 s so
    a cut lands mid-GOP and exercises the hidden pre-roll."""
    REAL_RUN(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
              "-i", f"testsrc2=size={size}:rate=30:duration={seconds}",
              "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
              "-c:v", "libx264", "-preset", "ultrafast", "-g", str(gop), "-pix_fmt", "yuv420p",
              "-c:a", "aac", str(path)], check=True)


def _frames(path, ss, n, accurate_source=True):
    """n small luma frames from `ss` (accurate decode)."""
    out = REAL_RUN(["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}", "-i", str(path),
                    "-frames:v", str(n), "-vf", "scale=160:90", "-f", "rawvideo",
                    "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, 90 * 160).astype(float)


def _codecs(path):
    out = REAL_RUN(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
                    "-of", "json", str(path)], capture_output=True, text=True).stdout
    return {s["codec_type"]: s["codec_name"] for s in json.loads(out)["streams"]}


def test_cut_from_full_docket_is_stream_copy_with_measured_t0(tmp_path, monkeypatch):
    vid = "testvid0001"
    work = tmp_path / vid
    work.mkdir()
    full = render.full_docket_path(vid, work)
    _synthetic(full)
    called = []
    monkeypatch.setattr(render, "SECTION_PLAYER_CLIENTS", ())  # yt-dlp must not be reached
    monkeypatch.setattr(render, "_run", lambda cmd, **kw: called.append(cmd) or REAL_RUN(cmd, check=True))
    # section 1.5 .. 7.5 (margin 2): starts mid-GOP (keyframes at 0, 2, 4 ...)
    path, t0 = render.download_section(vid, 3.5, 5.5, work / "case.mp4", margin_s=2.0)
    assert path.name == "case_1.50-7.50.mp4"
    assert t0 == pytest.approx(1.5, abs=1 / 30)
    cut = called[0]
    assert cut[0] == "ffmpeg" and "copy" in cut and "libx264" not in cut, "must be a stream copy"
    side = render.read_section_sidecar(path)
    assert side["t0_source_s"] == pytest.approx(t0) and side["reencoded"] is False
    assert side["method"].startswith("local full docket") and side["height"] == 720
    # The decoded frames of the section ARE the docket's frames at t0 + t:
    # each of the first 10 section frames finds its best match among docket
    # frames decoded from t0 - 0.5 s exactly 15 frames (0.5 s) in. The
    # hidden 1.5 s of GOP pre-roll in front of t0 would put it at -30.
    sec = _frames(path, 0.0, 10)
    ref = _frames(full, 1.0, 60)
    lags = [int(np.argmin(np.abs(ref - f).mean(axis=1))) - i for i, f in enumerate(sec)]
    assert lags == [15] * 10, lags


def test_cache_key_is_the_exact_window_and_reuse_is_validated(tmp_path, monkeypatch):
    vid = "testvid0002"
    work = tmp_path / vid
    work.mkdir()
    _synthetic(render.full_docket_path(vid, work), seconds=8.0)
    monkeypatch.setattr(render, "SECTION_PLAYER_CLIENTS", ())
    p1, o1 = render.download_section(vid, 2.76, 4.0, work / "c.mp4", margin_s=1.0)
    p2, o2 = render.download_section(vid, 2.26, 4.0, work / "c.mp4", margin_s=1.0)
    # Half a second apart used to resolve to ONE whole-second name.
    assert p1 != p2 and o1 == pytest.approx(1.76, abs=1 / 30) and o2 == pytest.approx(1.26, abs=1 / 30)
    old = p1.stat()
    os.utime(p1, (old.st_atime - 5 * 86400, old.st_mtime - 5 * 86400))   # a section from days ago
    p3, o3 = render.download_section(vid, 2.76, 4.0, work / "c.mp4", margin_s=1.0)
    assert (p3, o3) == (p1, o1) and p3.stat().st_ino == old.st_ino, "a valid cached file is reused"
    # ...and touched, so cleanup() does not sweep it from under the run using it.
    assert p3.stat().st_mtime >= old.st_mtime - 1


def test_cached_file_without_sidecar_is_set_aside_not_trusted(tmp_path, monkeypatch):
    vid = "testvid0003"
    work = tmp_path / vid
    work.mkdir()
    _synthetic(render.full_docket_path(vid, work), seconds=6.0)
    monkeypatch.setattr(render, "SECTION_PLAYER_CLIENTS", ())
    p, _ = render.download_section(vid, 2.0, 3.0, work / "c.mp4", margin_s=1.0)
    render.section_sidecar_path(p).unlink()
    ok, why = render.validate_section(p, 2.0, 3.0)
    assert not ok and "sidecar" in why
    p2, o2 = render.download_section(vid, 2.0, 3.0, work / "c.mp4", margin_s=1.0)
    assert p2 == p and render.read_section_sidecar(p2) is not None
    assert any(x.name.startswith(p.name + ".invalid-") for x in work.iterdir()), "old file kept, not deleted"


def test_cached_file_that_does_not_cover_the_window_is_rejected(tmp_path):
    f = tmp_path / "c_1.00-3.00.mp4"
    _synthetic(f, seconds=2.0)
    render.section_sidecar_path(f).write_text(json.dumps({"t0_source_s": 1.0}), encoding="utf-8")
    assert render.validate_section(f, 1.5, 2.5)[0]
    ok, why = render.validate_section(f, 1.5, 4.0)
    assert not ok and "covers" in why


def test_height_floor_refuses_a_low_section(tmp_path, monkeypatch):
    vid = "testvid0004"
    work = tmp_path / vid
    work.mkdir()
    _synthetic(render.full_docket_path(vid, work), seconds=6.0, size="640x360")
    monkeypatch.setattr(render, "SECTION_PLAYER_CLIENTS", ())
    with pytest.raises(render.SectionDownloadError, match="360p is under the 720p floor"):
        render.download_section(vid, 2.0, 3.0, work / "c.mp4", margin_s=1.0)
    # control: the same file passes a 360p floor
    p, _ = render.download_section(vid, 2.0, 3.0, work / "c.mp4", margin_s=1.0, min_height=360)
    assert p.exists()


def test_ytdlp_path_copies_and_falls_through_a_360p_client(tmp_path, monkeypatch):
    """web_embedded serves 360p (rejected), default serves 720p (accepted).
    No --force-keyframes-at-cuts, a >=720 format filter, default before the
    360p-only clients."""
    assert render.SECTION_PLAYER_CLIENTS.index("default") < render.SECTION_PLAYER_CLIENTS.index("mweb")
    src360, src720 = tmp_path / "s360.mp4", tmp_path / "s720.mp4"
    _synthetic(src360, seconds=10.0, size="640x360")
    _synthetic(src720, seconds=10.0)
    calls = []

    def fake_run(cmd, *a, **kw):
        if cmd and cmd[0] == "yt-dlp":
            calls.append(cmd)
            client = next((c.split("=", 1)[1] for c in cmd if c.startswith("youtube:player_client=")),
                          "default")
            out = cmd[cmd.index("-o") + 1]
            window = cmd[cmd.index("--download-sections") + 1].lstrip("*")
            s, e = (float(v) for v in window.split("-"))
            src = src360 if client == "web_embedded" else src720
            REAL_RUN(["ffmpeg", "-y", "-v", "error", "-ss", f"{s}", "-t", f"{e - s}", "-i", str(src),
                      "-c", "copy", out], check=True)
            return subprocess.CompletedProcess(cmd, 0, stdout="SECTION_FORMAT 136+140 1280x720\n",
                                               stderr="")
        return REAL_RUN(cmd, *a, **kw)

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    path, t0 = render.download_section("vidYT", 4.0, 6.0, tmp_path / "w" / "c.mp4", margin_s=2.0)
    assert [next((c.split("=", 1)[1] for c in cmd if c.startswith("youtube:player_client=")), "default")
            for cmd in calls] == ["web_embedded", "default"]
    for cmd in calls:
        assert "--force-keyframes-at-cuts" not in cmd
        assert any("height>=720" in c for c in cmd)
    side = render.read_section_sidecar(path)
    assert side["client"] == "default" and side["height"] == 720 and t0 == pytest.approx(2.0, abs=0.05)
    assert _codecs(path)["video"] == "h264"


def test_ytdlp_all_clients_low_is_an_error_naming_each(tmp_path, monkeypatch):
    src = tmp_path / "s.mp4"
    _synthetic(src, seconds=6.0, size="640x360")

    def fake_run(cmd, *a, **kw):
        if cmd and cmd[0] == "yt-dlp":
            REAL_RUN(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-c", "copy",
                      cmd[cmd.index("-o") + 1]], check=True)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return REAL_RUN(cmd, *a, **kw)

    monkeypatch.setattr(render.subprocess, "run", fake_run)
    with pytest.raises(render.SectionDownloadError) as exc:
        render.download_section("vidLOW", 2.0, 3.0, tmp_path / "w" / "c.mp4", margin_s=1.0,
                                clients=("web_embedded", "default"))
    assert "web_embedded: rejected" in str(exc.value) and "default: rejected" in str(exc.value)
    assert not list((tmp_path / "w").glob("*.mp4")), "rejected downloads are not left in the cache"


def test_a_failed_download_never_deletes_the_file_another_run_finished(tmp_path, monkeypatch):
    """Two runs wrote the same work/*.mp4 and a failure deleted the other's
    file. Each call now downloads to its own temp name; a failure clears only
    that, and a success is moved into place whole."""
    src = tmp_path / "s.mp4"
    _synthetic(src, seconds=6.0)
    final = tmp_path / "w" / "c_1.00-4.00.mp4"
    targets = []

    def racing_run(cmd, *a, **kw):
        if cmd and cmd[0] == "yt-dlp":
            out = Path(cmd[cmd.index("-o") + 1])
            targets.append(out)
            out.write_bytes(b"half a download")
            final.write_bytes(b"finished by the other run")   # the other run lands meanwhile
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="ERROR: 403")
        return REAL_RUN(cmd, *a, **kw)

    monkeypatch.setattr(render.subprocess, "run", racing_run)
    with pytest.raises(render.SectionDownloadError):
        render.download_section("vidRACE", 2.0, 3.0, tmp_path / "w" / "c.mp4", margin_s=1.0,
                                clients=("default",))
    assert targets and targets[0] != final, "yt-dlp writes a per-call temp name"
    assert final.read_bytes() == b"finished by the other run"
    assert sorted(p.name for p in (tmp_path / "w").iterdir()) == [final.name], "own temp cleared"

    # Positive control: a good download is published at the final name, with its sidecar.
    final.unlink()

    def good_run(cmd, *a, **kw):
        if cmd and cmd[0] == "yt-dlp":
            REAL_RUN(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-t", "3", "-i", str(src),
                      "-c", "copy", cmd[cmd.index("-o") + 1]], check=True)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return REAL_RUN(cmd, *a, **kw)

    monkeypatch.setattr(render.subprocess, "run", good_run)
    path, _ = render.download_section("vidRACE", 2.0, 3.0, tmp_path / "w" / "c.mp4", margin_s=1.0,
                                      clients=("default",))
    assert path == final and render.read_section_sidecar(path) is not None
    assert sorted(p.name for p in (tmp_path / "w").iterdir()) == [
        final.name, final.name + render.SECTION_SIDECAR_SUFFIX]
