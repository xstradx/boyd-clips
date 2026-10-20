"""Failure, missing output, caching, and exclusion controls for the batch worker."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess

import pytest

spec = importlib.util.spec_from_file_location("house_batch", Path(__file__).resolve().parents[1] / "tools/house_batch.py")
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    key = "2024-08-01_dxpgWApXbzs_5073"
    hdir = tmp_path / "out" / "review" / f"{key}_house"
    hdir.mkdir(parents=True)
    (hdir / "EDIT_PLAN.json").write_text('{"edit": [1, 10]}')
    (hdir / "words_large.json").write_text('[{"w": "hello", "s": 1.0}]')
    jobs = tmp_path / "batch"
    jobs.mkdir()
    (jobs / f"{key}.ready").touch()
    return jobs, key, hdir


def kind(cmd):
    joined = " ".join(map(str, cmd))
    return ("render" if "--stage" in cmd else "watch" if "house_watch.py" in joined
            else "finish" if "finish_case.py" in joined else "other")


def fake_chain(jobs, key, hdir, calls, watch_rc=0, finish_rc=0, finish_media=True):
    def run(cmd, **kwargs):
        calls.append(cmd)
        k = kind(cmd)
        if k == "render":
            final = jobs / "work" / "house_longform.mp4"
            final.parent.mkdir(exist_ok=True)
            final.write_bytes(b"video")
            batch.write_record(hdir / "RENDER.json", {"final": str(final)})
            return subprocess.CompletedProcess(cmd, 0)
        if k == "watch":
            return subprocess.CompletedProcess(cmd, watch_rc() if callable(watch_rc) else watch_rc)
        if k == "finish":
            if finish_media:
                out = jobs / key
                out.mkdir(exist_ok=True)
                (out / f"{key}_final.mp4").write_bytes(b"video")
                (out / f"{key}_small.mp4").write_bytes(b"video")
            return subprocess.CompletedProcess(cmd, finish_rc() if callable(finish_rc) else finish_rc)
        return subprocess.CompletedProcess(cmd, 1)
    return run


@pytest.fixture
def media_ok(monkeypatch):
    monkeypatch.setattr(batch, "readable_media", lambda p: p.is_file() and p.stat().st_size > 0)


def kinds(calls):
    return [kind(c) for c in calls]


def requeue(jobs, key):
    failed = jobs / f"{key}.failed"
    newer = failed.stat().st_mtime + 1
    os.utime(jobs / f"{key}.ready", (newer, newer))
    assert list(batch.pending(jobs)) == [key]


def test_failed_command_never_marks_rendered(case, monkeypatch):
    jobs, key, _ = case
    monkeypatch.setattr(batch, "run_process", lambda *a, **k: subprocess.CompletedProcess(a, 1))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert not (jobs / f"{key}.rendered").exists()
    assert "exit 1" in batch.read_record(jobs / f"{key}.failed")["reason"]
    assert list(batch.pending(jobs)) == []


def test_zero_exit_without_media_is_failure(case, monkeypatch):
    jobs, key, _ = case
    monkeypatch.setattr(batch, "run_process", lambda *a, **k: subprocess.CompletedProcess(a, 0))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert "without readable" in batch.read_record(jobs / f"{key}.failed")["reason"]
    assert not (jobs / f"{key}.house-rendered.json").exists()


def test_complete_case_gets_receipt_and_never_approves_paid_generation(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    assert done["status"] == "rendered" and done["watch"] == "ship" and done["editorial_review"] == "required"
    assert kinds(calls) == ["render", "watch", "finish"]
    render = calls[0]
    assert "--no-watch" in render and "--no-revise" in render
    assert all("--approve-voice" not in cmd for cmd in calls)
    assert list(batch.pending(jobs)) == []


def test_render_without_watch_flag_would_be_a_regression(case, monkeypatch, media_ok):
    """Negative control: the render stage itself never runs the watch-back."""
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    batch.render_case(jobs, key, jobs / "work")
    assert sum(k == "render" for k in kinds(calls)) == 1 and sum(k == "watch" for k in kinds(calls)) == 1


def test_watch_crash_keeps_render_and_requeue_only_watches(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, watch_rc=1))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["render", "watch"]
    failed = batch.read_record(jobs / f"{key}.failed")
    assert failed["status"] == "held" and "watch-back could not run" in failed["reason"]
    ck = batch.read_record(jobs / f"{key}.house-rendered.json")
    assert ck["final"] and "watch" not in ck
    assert not (jobs / f"{key}.rendered").exists()
    assert list(batch.pending(jobs)) == []                  # held until an explicit requeue

    requeue(jobs, key)
    calls.clear()
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, watch_rc=0))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["watch", "finish"]              # no second render


def test_watch_revise_holds_for_editor_and_never_renders_or_approves(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, watch_rc=batch.WATCH_REVISE_RC))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["render", "watch"]
    failed = batch.read_record(jobs / f"{key}.failed")
    assert failed["watch"] == "revise" and failed["editorial_review"] == "required"
    assert batch.read_record(jobs / f"{key}.house-rendered.json")["watch"]["verdict"] == "revise"
    assert not (jobs / f"{key}.rendered").exists()

    # a plain requeue neither re-renders nor re-rolls the watch-back into a pass
    requeue(jobs, key)
    calls.clear()
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, watch_rc=0))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert calls == []
    assert batch.read_record(jobs / f"{key}.failed")["editorial_review"] == "required"
    assert not (jobs / f"{key}.rendered").exists()


def test_finish_retry_reuses_completed_hearing_and_watch(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, finish_rc=1))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["render", "watch", "finish"]
    assert batch.read_record(jobs / f"{key}.house-rendered.json")["watch"]["verdict"] == "ship"

    requeue(jobs, key)
    calls.clear()
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["finish"]                        # neither render nor watch again


def test_finish_without_phone_copy_never_marks_rendered(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, finish_media=False))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert not (jobs / f"{key}.rendered").exists()
    assert "without readable final and phone" in batch.read_record(jobs / f"{key}.failed")["reason"]


def test_changed_transcript_rejects_checkpoint(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, finish_rc=1))
    batch.render_case(jobs, key, jobs / "work")
    (hdir / "words_large.json").write_text('[{"w": "hello.", "s": 1.0}]')   # re-heard words, same plan
    calls.clear()
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["render", "watch", "finish"]


def test_changed_plan_rejects_checkpoint(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls, finish_rc=1))
    batch.render_case(jobs, key, jobs / "work")
    (hdir / "EDIT_PLAN.json").write_text('{"edit": [1, 12]}')
    calls.clear()
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls)[0] == "render"


def test_checkpoint_without_words_binding_is_not_trusted(case, monkeypatch, media_ok):
    """A file that exists under the right plan is not enough: an old record without the words hash re-renders."""
    jobs, key, hdir = case
    media = jobs / "hearing.mp4"
    media.write_bytes(b"video")
    batch.write_record(jobs / f"{key}.house-rendered.json", {
        "plan": batch.plan_fingerprint(batch.read_record(hdir / "EDIT_PLAN.json")), "final": str(media)})
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls)[0] == "render"


def test_bound_checkpoint_is_reused(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    media = jobs / "hearing.mp4"
    media.write_bytes(b"video")
    batch.write_record(jobs / f"{key}.house-rendered.json", {**batch.render_identity(hdir), "final": str(media)})
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["watch", "finish"]
    assert str(media.resolve()) in calls[0]


def test_unreadable_checkpoint_media_re_renders(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    batch.write_record(jobs / f"{key}.house-rendered.json",
                       {**batch.render_identity(hdir), "final": str(jobs / "gone.mp4"),
                        "watch": {"verdict": "ship", "final": str(jobs / "gone.mp4")}})
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls) == ["render", "watch", "finish"]


def test_missing_words_holds_without_rendering(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    (hdir / "words_large.json").unlink()
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert calls == [] and "words_large.json" in batch.read_record(jobs / f"{key}.failed")["reason"]


def test_nested_paid_asset_workdir_is_kept(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    work = jobs / "work"
    nested = work / hdir.name / hdir.name
    nested.mkdir(parents=True)
    (nested / "EDIT_PLAN.json").write_text("{}")
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    batch.render_case(jobs, key, work)
    render = calls[0]
    assert render[render.index("--workdir") + 1] == str(work / hdir.name)


def test_arc_case_held_after_watch_and_before_finisher(tmp_path, monkeypatch, media_ok):
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    key = "2026-07-29_KWyT3gIkj_o_100"
    hdir = tmp_path / "out" / "review" / f"{key}_house"
    hdir.mkdir(parents=True)
    (hdir / "EDIT_PLAN.json").write_text('{"edit": [1, 10]}')
    (hdir / "words_large.json").write_text("[]")
    jobs = tmp_path / "batch"
    jobs.mkdir()
    (jobs / f"{key}.ready").touch()
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert "finish" not in kinds(calls)
    assert "arc stitch" in batch.read_record(jobs / f"{key}.failed")["reason"]
    assert not (jobs / f"{key}.rendered").exists()


def test_failed_case_needs_explicit_requeue(case):
    jobs, key, _ = case
    failure = jobs / f"{key}.failed"
    failure.touch()
    assert list(batch.pending(jobs)) == []
    newer = failure.stat().st_mtime + 1
    os.utime(jobs / f"{key}.ready", (newer, newer))
    assert list(batch.pending(jobs)) == [key]


def test_rendered_receipt_with_other_words_is_pending_again(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    media = jobs / "done.mp4"
    media.write_bytes(b"video")
    ident = batch.render_identity(hdir)
    batch.write_record(jobs / f"{key}.rendered", {"status": "rendered", **ident, "final": str(media),
                                                "phone": str(media)})
    assert list(batch.pending(jobs)) == []
    batch.write_record(jobs / f"{key}.rendered", {"status": "rendered", "plan": ident["plan"],
                                                  "words_sha256": "other", "final": str(media)})
    assert list(batch.pending(jobs)) == [key]


def test_os_lock_excludes_second_worker_and_releases_on_exit(tmp_path):
    with batch.queue_lock(tmp_path):
        with pytest.raises(OSError):
            with batch.queue_lock(tmp_path):
                pytest.fail("two queues acquired the same lock")
    with batch.queue_lock(tmp_path):
        pass


def test_lock_contention_exits_cleanly(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(batch, "active_render", lambda: pytest.fail("a busy queue must not look further"))
    with batch.queue_lock(tmp_path):
        assert batch.main(["--batch", str(tmp_path), "--once"]) == 75
    assert "another batch worker" in capsys.readouterr().out


@pytest.mark.parametrize("streams,duration,ok", [
    (["video", "audio"], 10, True), (["video"], 10, False),
    (["audio"], 10, False), (["video", "audio"], 0, False),
])
def test_media_requires_both_streams_and_positive_duration(tmp_path, monkeypatch, streams, duration, ok):
    media = tmp_path / "candidate.mp4"
    media.write_bytes(b"not trusted on existence alone")
    data = {"streams": [{"codec_type": s} for s in streams], "format": {"duration": duration}}
    monkeypatch.setattr(batch, "run_process", lambda *a, **kw: subprocess.CompletedProcess(a, 0, json.dumps(data)))
    assert batch.readable_media(media) is ok
