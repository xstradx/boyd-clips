"""Chunk resume for research/longform_style/run_chunks.py (2026-10-12).

A renderer that prints a `CHUNK_CACHE_V1` line lets run_chunks keep the parts it already finished and ffprobe-
validated. These tests drive run_chunks with a fake renderer and a fake ffprobe only: no video is rendered and
the real subprocess is never called. The legacy (no protocol) behaviour is covered in test_house_cli.py."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
VID = "2025-06-03_Of3WRJrWw0U_6925"


def _run_chunks():
    spec = importlib.util.spec_from_file_location("run_chunks_resume_under_test",
                                                  ROOT / "research" / "longform_style" / "run_chunks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Fake:
    """A fake renderer + ffprobe. `Popen` writes a part for the range it was handed and remembers the frame count
    ffprobe should report back; `finish` fails while `finish_rc` is set."""

    def __init__(self, rc, monkeypatch, part_dir, *, dur=120.0, fps=30, frames=3600,
                 width=1920, height=1080, identity="a" * 64, finish_rc=0, proto=True, qc_required=False):
        self.rc = rc
        self.part_dir = part_dir
        self.dur, self.fps, self.frames = dur, fps, frames
        self.width, self.height, self.identity = width, height, identity
        self.finish_rc = finish_rc
        self.proto = proto
        self.qc_required = qc_required
        self.popens, self.probes, self.finishes = [], [], []
        self.counts, self.probe_fail = {}, set()

        def fake_run(cmd, **kw):
            if "plan" in cmd:
                body = f"{self.dur:.1f} s, 4 segments, 12 shots\n"
                if self.proto:
                    stamp = {"identity": self.identity, "fps": self.fps, "frames": self.frames,
                             "width": self.width, "height": self.height, "qc_required": self.qc_required}
                    body += "CHUNK_CACHE_V1 " + json.dumps(stamp, sort_keys=True) + "\n"
                return rc.subprocess.CompletedProcess(cmd, 0, stdout=body, stderr="")
            if cmd and cmd[0] == "ffprobe":
                name = Path(cmd[-1]).name
                self.probes.append(name)
                if name in self.probe_fail:
                    return rc.subprocess.CompletedProcess(cmd, 0, stdout="", stderr="ffprobe: Invalid data found")
                n = self.counts.get(name)
                if n is None:
                    return rc.subprocess.CompletedProcess(cmd, 0, stdout='{"streams": []}', stderr="")
                stream = {"codec_type": "video", "width": self.width, "height": self.height,
                          "avg_frame_rate": f"{self.fps}/1", "nb_read_frames": str(n)}
                return rc.subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"streams": [stream]}), stderr="")
            if "finish" in cmd:
                self.finishes.append(cmd)
                if self.finish_rc:
                    return rc.subprocess.CompletedProcess(cmd, self.finish_rc)
                if self.part_dir is not None:
                    (self.part_dir / cmd[cmd.index("--out") + 1]).write_bytes(b"final")
                return rc.subprocess.CompletedProcess(cmd, 0)
            return rc.subprocess.CompletedProcess(cmd, 0)

        outer = self

        class FakePopen:
            def __init__(self, cmd, stdout=None, **kw):
                outer.popens.append(cmd)
                name = cmd[cmd.index("--out") + 1]
                a = float(cmd[cmd.index("--range") + 1])
                b = float(cmd[cmd.index("--range") + 2])
                outer.counts[name] = int(min(b * outer.fps, outer.frames)) - int(a * outer.fps)
                stdout.write(f"video {name} 0 100 qc issues: 0\n")
                stdout.flush()
                if outer.part_dir is not None:
                    (outer.part_dir / name).write_bytes(b"part " + name.encode())
                    if outer.qc_required:
                        (outer.part_dir / (name + ".qc.json")).write_text("[]")
                self.returncode = 0

            def poll(self):
                return 0

        monkeypatch.setattr(rc.subprocess, "run", fake_run)
        monkeypatch.setattr(rc.subprocess, "Popen", FakePopen)
        monkeypatch.setattr(rc.time, "sleep", lambda s: None)

    def names(self):
        return [Path(c[c.index("--out") + 1]).name for c in self.popens]

    def parts_of_last_finish(self):
        cmd = self.finishes[-1]
        return cmd[cmd.index("--parts") + 1:cmd.index("--out")]

    def manifest(self, stem="x"):
        return json.loads((self.part_dir / f"{stem}.run_manifest.json").read_text(encoding="utf-8"))


def _house(tmp_path):
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    return hdir


def _args(hdir, out="x.mp4", *extra):
    return ["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", out, *extra]


def test_protocol_parse():
    rc = _run_chunks()
    line = ('placed tag x\n120.0 s, 4 segments, 12 shots\n'
            'CHUNK_CACHE_V1 {"identity": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd", "fps": 30, "frames": 3600, "width": 1920, "height": 1080}\n')
    assert rc.protocol_of(line) == {"identity": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd", "fps": 30.0, "frames": 3600,
                                    "width": 1920, "height": 1080, "qc_required": False}
    assert rc.protocol_of("120.0 s, 4 segments\n") is None               # a legacy renderer: no tag
    assert rc.protocol_of("CHUNK_CACHE_V1\n") is None                    # a bare tag vouches for nothing
    assert rc.protocol_of("CHUNK_CACHE_V1 {not json}\n") is None
    assert rc.protocol_of('CHUNK_CACHE_V1 {"identity": "", "fps": 30, "frames": 10}\n') is None
    assert rc.protocol_of('CHUNK_CACHE_V1 {"identity": "short", "fps": 30, "frames": 10}\n') is None
    assert rc.expected_frames(0.0, 61.7, 30, 3600) == 1851
    assert rc.expected_frames(61.7, 120.0, 30, 3600) == 1749


def test_finish_failure_then_retry_reuses_every_chunk(tmp_path, monkeypatch, capsys):
    """The whole point: a crashed finish must not rebuild the body on the next run."""
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir, finish_rc=1)
    with pytest.raises(SystemExit, match="finish failed"):
        rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    made = fake.names()
    assert len(made) == 2
    assert sorted(fake.manifest()["chunks"]) == sorted(made)
    fake.finish_rc = 0
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.popens == []                                  # zero video processes on the retry
    assert fake.parts_of_last_finish() == made                # finish still sees both parts
    assert "resuming: 2 of 2 chunks kept" in capsys.readouterr().out


def test_two_valid_chunks_delete_one_rebuilds_only_that_chunk(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    made = fake.names()
    victim = made[0]
    (hdir / victim).unlink()
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == [victim]                           # exactly the missing part was re-rendered


def test_changed_renderer_identity_rebuilds_both_chunks(tmp_path, monkeypatch):
    """A new plan / words / track / settings / code / font changes the identity -> every receipt is stale."""
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    fake.popens.clear()
    fake.identity = "id-CHANGED"
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert sorted(fake.names()) == ["x_p00.mp4", "x_p01.mp4"]


def test_tampered_or_truncated_part_is_rebuilt(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    made = fake.names()
    (hdir / made[0]).write_bytes(b"same-size-differs")       # same length, different bytes -> SHA differs
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == [made[0]]
    (hdir / made[1]).write_bytes((hdir / made[1]).read_bytes()[:4])   # truncated -> size differs
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == [made[1]]


def test_missing_receipt_never_skips_an_existing_part(tmp_path, monkeypatch):
    """A part on disk with no receipt (or a deleted manifest) is untrusted and gets rebuilt."""
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert len(fake.names()) == 2
    (hdir / "x.run_manifest.json").unlink()
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert sorted(fake.names()) == ["x_p00.mp4", "x_p01.mp4"]


def test_failed_probe_is_never_cached_and_the_run_fails(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    fake.probe_fail.add("x_p01.mp4")
    with pytest.raises(SystemExit, match="chunks still failing"):
        rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    chunks = fake.manifest()["chunks"]
    assert "x_p00.mp4" in chunks and "x_p01.mp4" not in chunks


def test_auto_keeps_the_saved_partition_when_parallelism_changes(tmp_path, monkeypatch):
    """(--chunks auto) The number of parts never tracks the current free RAM: a resume keeps its ranges."""
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    monkeypatch.setattr(rc, "auto_chunks", lambda: 2)
    rc.main(_args(hdir, "x.mp4"))
    made = fake.names()
    assert len(made) == 2
    fake.popens.clear()
    monkeypatch.setattr(rc, "auto_chunks", lambda: 4)         # the machine freed up: more workers, same parts
    rc.main(_args(hdir, "x.mp4"))
    assert fake.popens == []
    assert fake.parts_of_last_finish() == made


def test_explicit_partition_change_safely_rebuilds(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "3"))
    assert sorted(fake.names()) == ["x_p00.mp4", "x_p01.mp4", "x_p02.mp4"]


def test_uncached_disk_estimate_does_not_count_the_kept_parts(tmp_path, monkeypatch):
    """Free space is judged against what still has to be written, so a resume is not refuted by its own parts."""
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    kept_all = rc.disk_need_gb(120.0, "tools/house_longform.py")
    resume = rc.disk_need_window_gb(120.0, 0.0, "tools/house_longform.py")   # finish only: nothing left to render
    assert resume < kept_all
    monkeypatch.setattr(rc.shutil, "disk_usage", lambda p: SimpleNamespace(free=(kept_all - 1.5) * 1e9))
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))            # full need would fail; the resume fits
    assert fake.popens == []
    fake.probes.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2", "--preflight"))   # the house chain's gate agrees, rendering nothing
    assert fake.popens == [] and fake.probes == []


def test_legacy_renderer_gets_no_manifest_and_no_ffprobe(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir, proto=False)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.probes == [] and fake.popens and not (hdir / "x.run_manifest.json").exists()


def test_preflight_stays_no_render_with_the_protocol(tmp_path, monkeypatch, capsys):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--preflight"))
    assert fake.popens == [] and fake.probes == [] and fake.finishes == []
    assert not (hdir / "x.run_manifest.json").exists()
    assert "preflight ok: 120.0 s body" in capsys.readouterr().out


def test_missing_or_changed_qc_rebuilds_only_its_part(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir, qc_required=True)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    fake.popens.clear()
    (hdir / "x_p00.mp4.qc.json").unlink()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == ["x_p00.mp4"]
    fake.popens.clear()
    (hdir / "x_p01.mp4.qc.json").write_text(json.dumps(["altered QC"]))
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == ["x_p01.mp4"]


def test_fractional_last_frame_is_not_lost_to_printed_duration(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir, dur=6.03, frames=181)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert sum(fake.counts.values()) == 181
    assert sum(e["frames"] for e in fake.manifest()["chunks"].values()) == 181


@pytest.mark.parametrize("bad", [{"avg_frame_rate": "60/1"}, {"width": 1}, {"height": 1},
                                  {"nb_read_frames": "89"}, {"avg_frame_rate": "nan/1"}])
def test_probe_rejects_wrong_timing_dimensions_or_count(bad):
    rc = _run_chunks()
    valid = {"codec_type": "video", "width": 1920, "height": 1080,
             "avg_frame_rate": "30/1", "nb_read_frames": "90"}
    assert rc.valid_probe(valid, 90, 1920, 1080, 30)
    assert not rc.valid_probe({**valid, **bad}, 90, 1920, 1080, 30)


def test_completed_chunk_is_saved_before_another_chunk_is_interrupted(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    original = rc.subprocess.Popen
    killed = []

    class Interrupted(original):
        def __init__(self, cmd, **kw):
            super().__init__(cmd, **kw)
            self.name = cmd[cmd.index("--out") + 1]
        def poll(self):
            if self.name == "x_p01.mp4":
                raise KeyboardInterrupt()
            return 0
        def kill(self):
            killed.append(self.name)
        def wait(self):
            return 1

    monkeypatch.setattr(rc.subprocess, "Popen", Interrupted)
    with pytest.raises(KeyboardInterrupt):
        rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert set(fake.manifest()["chunks"]) == {"x_p00.mp4"}
    assert killed == ["x_p01.mp4"]
    monkeypatch.setattr(rc.subprocess, "Popen", original)
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    assert fake.names() == ["x_p01.mp4"]


@pytest.mark.parametrize("partition", [[[0, 60, "../escape.mp4"], [60, 120, "x_p01.mp4"]],
                                       [[0, 60, "x_p00.mp4"], [61, 120, "x_p01.mp4"]],
                                       [[0, 60, "x_p00.mp4"]]])
def test_invalid_saved_partition_never_becomes_a_partial_render(partition):
    rc = _run_chunks()
    assert rc.partition_of({"stem": "x", "frames": 3600, "fps": 30, "partition": partition}) is None


def test_preflight_counts_new_parts_for_an_explicit_repartition(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = _house(tmp_path)
    fake = _Fake(rc, monkeypatch, hdir)
    rc.main(_args(hdir, "x.mp4", "--chunks", "2"))
    windows = []
    monkeypatch.setattr(rc, "_disk_gate", lambda folder, dur, script, window: windows.append(window))
    fake.popens.clear()
    rc.main(_args(hdir, "x.mp4", "--chunks", "3", "--preflight"))
    assert windows == [120.0]
    assert not fake.popens
