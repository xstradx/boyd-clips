"""Positive and isolated negative controls for the sampled join measurement, without model vision."""
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_arc as ha  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(
    subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode != 0, reason="ffmpeg not available")


@needs_ffmpeg
def test_same_rgb_picture_encoded_601_and_709_matches(tmp_path):
    # Real RGB picture, with substantial colored regions; a pure gray fixture would not test matrix conversion.
    yy, xx = np.mgrid[:180, :320]
    rgb = np.stack((xx * 255 // 319, yy * 255 // 179, (xx + yy) * 255 // 498), axis=2).astype(np.uint8)
    files = []
    for matrix, tag in (("bt601", None), ("bt709", "bt709")):
        out = tmp_path / f"{matrix}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", "320x180", "-r", "30", "-i", "-", "-vf",
                        f"scale=320:180:out_color_matrix={matrix}:out_range=tv,format=yuv420p"
                        + (",setparams=colorspace=unknown:range=unspecified" if not tag else ""),
                        "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0",
                        *(["-colorspace", tag, "-color_range", "tv"] if tag else []), str(out)],
                       input=rgb.tobytes() * 3, capture_output=True, check=True)
        files.append(out)
    a, meta_a = ha.comparison_frames(files[0], 0, 3)
    b, meta_b = ha.comparison_frames(files[1], 0, 3)
    assert np.abs(a - b).mean() < ha.MATCH_DIFF
    assert meta_a["input_matrix"] == "bt601" and meta_b["input_matrix"] == "bt709"
    assert meta_a["matrix_origin"] == "ffmpeg_default" and meta_b["matrix_origin"] == "stream_metadata"
    assert meta_a["luma_units"] == "full_range_0_255"
    # The untagged producer default is recorded as an assumption, not promoted to metadata evidence.
    assumed = dict(ha.probe(files[0]), color_space=None, color_range=None)
    same, inferred = ha.comparison_frames(files[0], 0, 3, info=assumed)
    assert np.array_equal(a, same)
    assert inferred["matrix_origin"] == "ffmpeg_default" and inferred["declared_matrix"] is None
    wrong_range, _ = ha.comparison_frames(files[0], 0, 3, info=dict(assumed, color_range="pc"))
    assert np.abs(wrong_range - b).mean() > ha.MATCH_DIFF


@needs_ffmpeg
def test_dynamic_frame_displacement_fails_and_eof_is_explicit(tmp_path):
    source = tmp_path / "dynamic.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "nullsrc=s=320x180:r=30:d=0.4", "-vf", "geq=lum='32+N*16':cb=128:cr=128",
                    "-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_range", "tv", str(source)], capture_output=True, check=True)
    intended, _ = ha.comparison_frames(source, 3, 3)
    displaced, _ = ha.comparison_frames(source, 4, 3)
    assert np.all(np.abs(intended - displaced).mean(axis=(1, 2)) > ha.MATCH_DIFF)
    with pytest.raises(ha.Refused, match="expected 6 frames, got 2"):
        ha.gray_frames(source, 10, 6)
    assert len(ha.gray_frames(source, 10, 6, allow_short=True)) == 2
    # refine_cut may deliberately request beyond EOF, while mandatory join windows may not.
    assert isinstance(ha.refine_cut(source, 11 / 30, 30), float)


@pytest.mark.parametrize("returncode,data,error,pattern", [
    (1, b"", b"decode failed", "frame decode failed"),
    (0, bytes(320 * 180 + 1), b"", "partial frame bytes"),
    (0, bytes(320 * 180), b"", "expected 3 frames, got 1"),
    (0, b"", b"", "expected 3 frames, got 0"),
    (0, bytes(3 * 320 * 180), b"corrupt packet", "frame decode failed"),
], ids=["nonzero_exit", "partial_bytes", "short_count", "zero_count", "decode_error_stderr"])
def test_decode_failures_never_become_frames(monkeypatch, returncode, data, error, pattern):
    monkeypatch.setattr(ha.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=returncode, stdout=data, stderr=error))
    with pytest.raises(ha.Refused, match=pattern):
        ha.gray_frames("missing_or_corrupt.mp4", 0, 3)


def _join_control(monkeypatch):
    info = {"dur": 2.0, "has_video": True, "has_audio": True, "fps": 30, "v0": 0,
            "color_space": "bt709", "color_range": "tv"}
    outgoing = np.full((3, 180, 320), 100, np.float32)
    incoming = np.full((3, 180, 320), 120, np.float32)
    windows = {"final": np.concatenate((outgoing, incoming)), "outgoing": outgoing, "incoming": incoming}
    monkeypatch.setattr(ha, "probe", lambda p: info)
    monkeypatch.setattr(ha, "read_audio", lambda *a, **k: np.full((96000, 2), 0.1, np.float32))
    monkeypatch.setattr(ha, "loudness", lambda a: {"I": -14.0, "TP": -1.0})
    monkeypatch.setattr(ha, "join_loudness", lambda *a: [
        {"index": 1, "at": 1.0, "from": "outgoing", "to": "incoming", "jump_lu": 0.0, "exempt": None}])
    monkeypatch.setattr(ha, "gray_frames", lambda p, *a, **k: windows[str(p)])
    monkeypatch.setattr(ha, "comparison_frames", lambda p, *a, **k: (windows[str(p)], {"test": True}))
    parts = [{"id": p, "out_in": float(i), "out_out": float(i + 1), "lo": 0.0, "hi": 1.0,
              "file": p, "info": info} for i, p in enumerate(("outgoing", "incoming"))]
    return {"parts": parts, "total": 2.0}, windows


def test_static_match_does_not_claim_temporal_alignment(monkeypatch):
    arc, _ = _join_control(monkeypatch)
    receipt = ha.measure_final(Path("final"), arc)
    j = receipt["joins"][0]
    assert receipt["technical_status"] == "PASS" and j["frames_within_tolerance"] is True
    assert j["frames_exact"] is None and j["frame_alignment"] == "NOT_ESTABLISHED"
    assert j["frame_counts"] == {"final": 6, "outgoing": 3, "incoming": 3}


def test_isolated_black_replacement_fails_with_unchanged_audio(monkeypatch):
    arc, windows = _join_control(monkeypatch)
    windows["final"][2] = 0
    receipt = ha.measure_final(Path("final"), arc)
    j = receipt["joins"][0]
    assert receipt["technical_status"] == "FAIL" and receipt["definite_failure_joins"] == [1]
    assert j["ok"] is False and j["black_made_by_join"] and j["frames_within_tolerance"] is False
    assert j["jump_lu"] == 0.0


def test_isolated_dynamic_displacement_fails_without_black_or_audio_failure(monkeypatch):
    arc, windows = _join_control(monkeypatch)
    windows["outgoing"][:] = np.array([60, 80, 100], np.float32)[:, None, None]
    windows["incoming"][:] = np.array([120, 140, 160], np.float32)[:, None, None]
    windows["final"][:] = np.concatenate((windows["outgoing"], windows["incoming"])) + 20
    receipt = ha.measure_final(Path("final"), arc)
    j = receipt["joins"][0]
    assert j["ok"] is False and j["frame_comparison_status"] == "MISMATCH"
    assert not j["black_frames"] and j["jump_lu"] == 0.0 and j["dead_air_s"] == 0.0


def test_complete_overlay_is_unknown_and_never_technical_pass(monkeypatch):
    arc, _ = _join_control(monkeypatch)
    arc["overlay_spans"] = [(0.9, 1.1)]
    receipt = ha.measure_final(Path("final"), arc)
    j = receipt["joins"][0]
    assert j["ok"] is None and j["frames_exact"] is None and j["frames_within_tolerance"] is None
    assert j["frame_comparison_status"] == "UNKNOWN_OVERLAY"
    assert receipt["technical_status"] == "CHECKS_INCOMPLETE" and receipt["unknown_joins"] == [1]
    assert not receipt["all_joins_ok"] and receipt["definite_failure_joins"] == []
    json.dumps(receipt)  # Nulls remain JSON null, not invented pass strings.


@pytest.mark.parametrize("missing", ["final", "outgoing", "incoming"])
def test_overlay_missing_frames_is_hard_failure(monkeypatch, missing):
    arc, windows = _join_control(monkeypatch)
    arc["overlay_spans"] = [(0.9, 1.1)]
    windows[missing] = np.empty((0, 180, 320), np.float32)
    with pytest.raises(ha.Refused, match="mandatory frame counts"):
        ha.measure_final(Path("final"), arc)


def test_overlay_does_not_hide_definite_black_failure(monkeypatch):
    arc, windows = _join_control(monkeypatch)
    arc["overlay_spans"] = [(0.9, 1.1)]
    windows["final"][2] = 0
    receipt = ha.measure_final(Path("final"), arc)
    assert receipt["technical_status"] == "FAIL" and receipt["joins"][0]["ok"] is False


@pytest.mark.parametrize("returncode,data,error,pattern", [
    (1, b"", b"decoder failed", "audio decode failed"),
    (0, bytes(9), b"", "malformed stereo PCM"),
    (0, b"", b"", "no samples"),
    (0, bytes(800), b"", "incomplete PCM"),
    (0, np.full((48000, 2), np.nan, np.float32).tobytes(), b"", "non-finite PCM"),
    (0, bytes(48000 * 8), b"corrupt packet", "audio decode failed"),
], ids=["nonzero_exit", "partial_pcm", "zero_pcm", "truncated_pcm", "nan_pcm", "error_stderr"])
def test_audio_decode_failure_does_not_become_silence(monkeypatch, returncode, data, error, pattern):
    monkeypatch.setattr(ha.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=returncode, stdout=data, stderr=error))
    with pytest.raises(ha.Refused, match=pattern):
        ha.read_audio("source", 0.0, 1.0, info={"dur": 1.0, "has_audio": True})


def test_declared_absent_audio_or_outside_handle_needs_no_decoder(monkeypatch):
    def unwanted_decode(*a, **k):
        raise AssertionError("Explicitly absent audio must not attempt a failing decode")
    monkeypatch.setattr(ha.subprocess, "run", unwanted_decode)
    missing_stream = ha.read_audio("source", 0.0, 1.0, info={"dur": 1.0, "has_audio": False})
    eof_handle = ha.read_audio("source", 1.0, 0.3, info={"dur": 1.0, "has_audio": True, "aend": 1.0})
    assert missing_stream.shape == (48000, 2) and not missing_stream.any()
    assert eof_handle.shape == (14400, 2) and not eof_handle.any()


def test_valid_pcm_silence_and_declared_end_padding_are_preserved(monkeypatch):
    silence = np.zeros((12000, 2), np.float32).tobytes()
    monkeypatch.setattr(ha.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=silence, stderr=b""))
    got = ha.read_audio("source", 0.0, 1.0, info={"dur": 1.0, "has_audio": True, "aend": 0.25})
    assert got.shape == (48000, 2) and not got.any()


@pytest.mark.parametrize("returncode,stderr,pattern", [
    (1, b"Conversion failed", "loudness measurement failed"),
    (0, b"no result produced", "missing its required summary"),
    (0, b"Summary:\nI: -14.0 LUFS\n", "missing integrated loudness or true peak"),
    (0, b"Error decoding input\nSummary:\nI: -14.0 LUFS\nPeak: -1.0 dBFS", "measurement failed"),
], ids=["failed_process", "missing_summary", "missing_peak", "error_before_summary"])
def test_loudness_failure_cannot_turn_into_fake_silence(monkeypatch, returncode, stderr, pattern):
    monkeypatch.setattr(ha.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=returncode, stdout=b"", stderr=stderr))
    with pytest.raises(ha.Refused, match=pattern):
        ha.loudness(np.zeros((48000, 2), np.float32))


def test_exempt_parts_do_not_hide_audio_decoder_failure(monkeypatch):
    production_reader = ha.read_audio
    arc, _ = _join_control(monkeypatch)
    for part in arc["parts"]:
        part["exempt"] = "as mastered"
    monkeypatch.setattr(ha, "read_audio", production_reader)
    monkeypatch.setattr(ha.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout=b"", stderr=b"broken audio decoder"))
    with pytest.raises(ha.Refused, match="audio decode failed"):
        ha.measure_final(Path("final"), arc)


def test_exempt_finished_video_still_requires_an_audio_stream(monkeypatch):
    arc, _ = _join_control(monkeypatch)
    for part in arc["parts"]:
        part["exempt"] = "as mastered"
    monkeypatch.setattr(ha, "probe", lambda p: {"dur": 2.0, "has_video": True, "has_audio": False})
    with pytest.raises(ha.Refused, match="no required audio stream"):
        ha.measure_final(Path("final"), arc)


@needs_ffmpeg
def test_real_digital_silence_is_valid_audio_and_can_be_exempt(tmp_path, monkeypatch):
    source = tmp_path / "silence.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-t", "1", "-c:a", "aac", str(source)], capture_output=True, check=True)
    decoded = ha.read_audio(source, 0.0, 1.0)
    assert decoded.shape == (48000, 2) and not decoded.any()
    measured = ha.loudness(decoded)
    assert measured["I"] <= -70.0 and measured["TP"] <= -120.0
    arc, _ = _join_control(monkeypatch)
    for part in arc["parts"]:
        part.update(exempt="silent end screen", silent=True, edge_silence=[1.0, 1.0])
    monkeypatch.setattr(ha, "read_audio", lambda *a, **k: np.concatenate((decoded, decoded)))
    monkeypatch.setattr(ha, "loudness", lambda a: measured)
    receipt = ha.measure_final(Path("final"), arc)
    assert receipt["technical_status"] == "PASS" and receipt["all_parts_ok"]


def test_assembly_hashes_include_declared_distinct_inputs_and_refuse_missing(tmp_path):
    names = ("video.mp4", "audio.wav", "overlay.png", "plan.json", "words.json", "timeline.json",
             "records.json", "video.mp4.stamp.json", "card_spec.json")
    paths = {name: tmp_path / name for name in names}
    for name, path in paths.items():
        path.write_bytes(name.encode())
    stamp = {"plan": str(paths["plan.json"]), "words": str(paths["words.json"]),
             "timeline": str(paths["timeline.json"]), "sidecar": str(paths["video.mp4.stamp.json"]),
             "inputs": {"card_spec.json": "producer_hash"}}
    part = {"file": paths["video.mp4"], "spec": {"audio": {"file": "audio.wav"}},
            "stamp": stamp, "record_files": [paths["records.json"]]}
    arc = {"base": tmp_path, "arc": {"overlays": [{"file": "overlay.png"}]}, "parts": [part, part]}
    got = ha.assembly_input_hashes(arc)
    assert set(got) == {str(path.resolve()) for path in paths.values()}
    assert all(got[str(path.resolve())] == ha.sha256_file(path) for path in paths.values())
    paths["audio.wav"].unlink()
    with pytest.raises(ha.Refused, match="assembly input is missing"):
        ha.assembly_input_hashes(arc)


@pytest.mark.parametrize("changed_input", ["video", "recipe", "metadata"])
def test_stitch_never_writes_acceptance_if_inputs_change_during_assembly(tmp_path, monkeypatch, changed_input):
    recipe, video, metadata = (tmp_path / name for name in ("arc.json", "source.mp4", "plan.json"))
    recipe.write_bytes(b"{} \n")
    video.write_bytes(b"video0")
    metadata.write_bytes(b"plan0")
    part = {"file": video, "spec": {}, "stamp": {"plan": str(metadata)}}
    arc = {"base": tmp_path, "parts": [part], "arc": {}, "total": 1.0,
           "identity_override": None, "identity_problems": [], "identity": None, "chapters": {"list": []}}
    monkeypatch.setattr(ha, "load_arc", lambda *a: arc)
    monkeypatch.setattr(ha, "build_audio", lambda *a: (np.zeros((48000, 2), np.float32), []))

    def changed_render(A, wav, out, **kwargs):
        out.write_bytes(b"assembled candidate bytes")
        target = {"recipe": recipe, "video": video, "metadata": metadata}[changed_input]
        before = target.stat()
        contents = bytearray(target.read_bytes())
        contents[-1] = 32 if changed_input == "recipe" else ord("1")
        target.write_bytes(contents)
        os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))  # Same path, size and mtime; bytes changed.
        return []

    monkeypatch.setattr(ha, "render_video", changed_render)
    monkeypatch.setattr(ha, "measure_final", lambda *a: {"technical_status": "PASS"})
    out = tmp_path / "candidate.mp4"
    with pytest.raises(ha.Refused, match="changed during assembly"):
        ha.stitch(recipe, out, log=lambda *a: None)
    assert out.read_bytes() == b"assembled candidate bytes"
    assert not out.with_name(out.name + ".timeline.json").exists()
