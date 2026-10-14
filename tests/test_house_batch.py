"""Failure, missing output, caching, and exclusion controls for the batch worker."""
import importlib.util
import json
import os
import hashlib
import shutil
from pathlib import Path
import subprocess

import pytest

spec = importlib.util.spec_from_file_location("house_batch", Path(__file__).resolve().parents[1] / "tools/house_batch.py")
batch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(batch)


@pytest.fixture(autouse=True)
def enabled_review_by_default(monkeypatch):
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: True)


def stamped_hearing(hdir, final, content=b"video"):
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(content)
    for name in ("EDIT_PLAN.json", "words_large.json"):
        if final.parent != hdir:
            shutil.copy2(hdir / name, final.parent / name)
    stamp = hashlib.sha256((final.parent / "EDIT_PLAN.json").read_bytes()
                           + (final.parent / "words_large.json").read_bytes()).hexdigest()
    batch.write_record(final.with_name(final.name + ".timeline.json"),
                       {"final": str(final), "total_s": 10, "plan_sha256": stamp})
    return final


def stamped_stitch(jobs, key, final, status="PASS"):
    """A fake assembly still declares its real fixture recipe and every source byte hash."""
    source = Path(batch.read_record(jobs / f"{key}.house-rendered.json")["final"])
    arc = final.parent / "arc.json"
    card, sting, overlay, audio = (final.parent / "outcome.mp4", jobs / "sting.mp4",
                                    jobs / "overlay.png", jobs / "room.wav")
    for path in (card, sting, overlay, audio):
        path.write_bytes(path.name.encode())
    batch.write_record(arc, {"parts": [
        {"id": "body", "kind": "segment", "render": str(source), "audio": {"file": str(audio)}},
        {"id": "card", "kind": "card", "file": str(card)},
        {"id": "sting", "kind": "sting", "file": str(sting)}],
        "overlays": [{"file": str(overlay), "at": 1, "dur": 1}]})
    stamp = {"timeline": str(source.with_name(source.name + ".timeline.json")),
             "plan": str(source.parent / "EDIT_PLAN.json"), "words": str(source.parent / "words_large.json")}
    side_records = source.parent / "RECORDS.json"
    side_records.write_text('{"so":"fixture"}')
    card_input = final.parent / "outcome-background.png"
    card_input.write_bytes(b"card background fixture")
    sidecar = card.with_name(card.name + ".stamp.json")
    batch.write_record(sidecar, {"inputs": {card_input.name: batch.file_sha256(card_input)}})
    inputs = {str(path.resolve()): batch.file_sha256(path)
              for path in [source, card, sting, overlay, audio, side_records, sidecar, card_input]
              + [Path(p) for p in stamp.values()]}
    batch.write_record(final.with_name(final.name + ".timeline.json"), {
        "final": str(final), "final_sha256": batch.file_sha256(final),
        "arc": str(arc), "arc_sha256": batch.file_sha256(arc), "source_sha256": inputs,
        "parts": [{"id": "body", "file": str(source), "stamp": stamp},
                  {"id": "card", "file": str(card), "stamp": {
                      "sidecar": str(sidecar), "inputs": {card_input.name: batch.file_sha256(card_input)}}},
                  {"id": "sting", "file": str(sting)}],
        "overlays": [{"file": str(overlay), "at": 1, "dur": 1}],
        "measured": {"technical_status": status}})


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
            stamped_hearing(hdir, final)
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
                final = out / f"{key}_final.mp4"
                stamped_stitch(jobs, key, final)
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
    assert done["status"] == "candidate" and done["watch"] == "ship" and done["editorial_review"] == "required"
    assert done["approval"] == "not_granted" and done["technical_status"] == "PASS"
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
    stamped_hearing(hdir, media)
    batch.write_record(jobs / f"{key}.house-rendered.json", {
        "plan": batch.plan_fingerprint(batch.read_record(hdir / "EDIT_PLAN.json")), "final": str(media)})
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    assert kinds(calls)[0] == "render"


def test_bound_checkpoint_is_reused(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    media = jobs / "hearing.mp4"
    stamped_hearing(hdir, media)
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
    key = "2026-03-02_fD4If16-cpA_100"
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
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, []))
    assert batch.render_case(jobs, key, jobs / "work")
    assert list(batch.pending(jobs)) == []
    done = batch.read_record(jobs / f"{key}.rendered")
    done["words_sha256"] = "other"
    batch.write_record(jobs / f"{key}.rendered", done)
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


def test_disabled_review_finishes_one_candidate_without_revision_or_rerender(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls,
                                                       watch_rc=batch.WATCH_NOT_REVIEWED_RC))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    assert kinds(calls) == ["render", "watch", "finish"]
    assert done["status"] == "candidate" and done["watch"] == "not_reviewed"
    assert done["approval"] == "not_granted" and done["editorial_review"] == "required"
    assert done["assembly"] == "complete" and done["technical_status"] == "PASS"
    assert done["final_sha256"] == batch.file_sha256(Path(done["final"]))
    assert not (jobs / f"{key}.failed").exists()
    assert list(batch.pending(jobs)) == []


@pytest.mark.parametrize("old_verdict", ["ship", "revise"])
def test_disabled_review_preserves_legacy_opinion_as_history(case, monkeypatch, media_ok, old_verdict):
    jobs, key, hdir = case
    body = stamped_hearing(hdir, jobs / "work" / "hearing.mp4")
    batch.write_record(jobs / f"{key}.house-rendered.json", {
        **batch.render_identity(hdir), "final": str(body),
        "watch": {"verdict": old_verdict, "final": str(body), "notes": "keep this finding"}})
    old_failure = jobs / f"{key}.failed"
    batch.write_record(old_failure, {"stage": "review", "reason": "previous opinion"})
    calls = []
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls,
                                                       watch_rc=batch.WATCH_NOT_REVIEWED_RC))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    assert kinds(calls) == ["watch", "finish"]
    assert done["watch"] == "not_reviewed" and done["approval"] == "not_granted"
    assert done["watch_history"][0]["verdict"] == old_verdict
    assert done["watch_history"][0]["notes"] == "keep this finding"
    assert len(list(jobs.glob(f"{key}.failed.previous.*"))) == 1


def test_candidate_incomplete_checks_do_not_pass_or_start_another_render(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    base = fake_chain(jobs, key, hdir, calls, watch_rc=batch.WATCH_NOT_REVIEWED_RC)
    def run(cmd, **kwargs):
        if kind(cmd) != "finish":
            return base(cmd, **kwargs)
        calls.append(cmd)
        out = jobs / key
        out.mkdir()
        final = out / f"{key}_final.mp4"
        final.write_bytes(b"candidate with unknown overlay checks")
        stamped_stitch(jobs, key, final, "CHECKS_INCOMPLETE")
        return subprocess.CompletedProcess(cmd, 1)
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(batch, "run_process", run)
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    assert done["technical_status"] == "CHECKS_INCOMPLETE" and done["assembly"] == "incomplete"
    assert done["phone"] is None and done["phone_sha256"] is None
    assert done["approval"] == "not_granted" and done["editorial_review"] == "required"
    assert list(batch.pending(jobs)) == []
    assert kinds(calls) == ["render", "watch", "finish"]


def test_stale_incomplete_receipt_cannot_hide_a_real_finish_failure(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    out = jobs / key
    out.mkdir()
    final = out / f"{key}_final.mp4"
    final.write_bytes(b"old candidate")
    tl = final.with_name(final.name + ".timeline.json")
    batch.write_record(tl, {"final_sha256": batch.file_sha256(final),
                            "measured": {"technical_status": "CHECKS_INCOMPLETE"}})
    os.utime(tl, (1, 1))
    calls = []
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls,
        watch_rc=batch.WATCH_NOT_REVIEWED_RC, finish_rc=1, finish_media=False))
    assert not batch.render_case(jobs, key, jobs / "work")
    assert not (jobs / f"{key}.rendered").exists()
    assert batch.read_record(jobs / f"{key}.failed")["stage"] == "finish"


def test_zero_exit_cannot_clear_a_definite_measured_failure(case, monkeypatch, media_ok):
    jobs, key, hdir = case
    calls = []
    base = fake_chain(jobs, key, hdir, calls, watch_rc=batch.WATCH_NOT_REVIEWED_RC)
    def run(cmd, **kwargs):
        result = base(cmd, **kwargs)
        if kind(cmd) == "finish":
            final = jobs / key / f"{key}_final.mp4"
            batch.write_record(final.with_name(final.name + ".timeline.json"), {
                "final_sha256": batch.file_sha256(final),
                "measured": {"technical_status": "FAIL", "definite_failure_joins": [3]}})
        return result
    monkeypatch.setattr(batch, "model_vision_enabled", lambda: False)
    monkeypatch.setattr(batch, "run_process", run)
    assert not batch.render_case(jobs, key, jobs / "work")
    assert not (jobs / f"{key}.rendered").exists()
    assert "definite technical failure" in batch.read_record(jobs / f"{key}.failed")["reason"]


def test_same_path_replaced_body_cannot_reuse_old_ship(case, media_ok):
    jobs, key, hdir = case
    body = stamped_hearing(hdir, jobs / "work" / "hearing.mp4")
    cache = {**batch.render_identity(hdir), "final": str(body), "final_sha256": batch.file_sha256(body),
             "watch": {"verdict": "ship", "final": str(body)}}
    assert batch.checkpoint_valid(cache, batch.render_identity(hdir))
    body.write_bytes(b"different media under the same filename")
    assert not batch.checkpoint_valid(cache, batch.render_identity(hdir))


@pytest.mark.parametrize("identifier", ["5uEuEMxDCrY", "-2mn6E0yv4I", "KWyT3gIkj_o"])
def test_owner_hold_excludes_before_case_io(tmp_path, monkeypatch, identifier):
    key = f"2026-10-13_{identifier}_100"
    (tmp_path / f"{key}.ready").touch()
    def unexpected(*args, **kwargs):
        pytest.fail("owner-held case inputs or receipts were accessed")
    monkeypatch.setattr(batch, "read_record", unexpected)
    monkeypatch.setattr(batch, "render_identity", unexpected)
    assert list(batch.pending(tmp_path)) == []
    assert not batch.render_case(tmp_path, key, tmp_path / "work")
    assert list(tmp_path.iterdir()) == [tmp_path / f"{key}.ready"]


def test_idle_queue_reports_holds_instead_of_batch_acceptance(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace
    key = "nonheld_case"
    ready = tmp_path / f"{key}.ready"
    ready.touch()
    batch.write_record(tmp_path / f"{key}.failed", {"status": "held", "stage": "finish"})
    monkeypatch.setattr(batch, "active_render", lambda: False)
    monkeypatch.setattr(batch, "render_identity", lambda p: {"plan": "x", "words_sha256": "y"})
    assert batch.run_queue(SimpleNamespace(batch=tmp_path, once=False, work_root=tmp_path)) == 0
    output = capsys.readouterr().out
    assert "QUEUE IDLE (not acceptance)" in output and '"held": 1' in output
    assert "QUEUE IDLE" in (tmp_path / "STATUS.txt").read_text()


@pytest.mark.parametrize("changed", ["recipe", "outcome", "sting", "overlay", "alternate_audio", "source_timeline"])
def test_candidate_reuse_binds_recipe_and_each_distinct_stitch_input(case, monkeypatch, media_ok, changed):
    jobs, key, hdir = case
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, []))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    identity = batch.render_identity(hdir)
    assert batch.candidate_valid(done, identity)
    targets = {"recipe": Path(done["arc"]), "outcome": jobs / key / "outcome.mp4",
               "sting": jobs / "sting.mp4", "overlay": jobs / "overlay.png",
               "alternate_audio": jobs / "room.wav",
               "source_timeline": Path(done["source_final"]).with_name("house_longform.mp4.timeline.json")}
    target = targets[changed]
    if changed in ("recipe", "source_timeline"):
        data = json.loads(target.read_text())
        data["changed_after_assembly"] = True
        target.write_text(json.dumps(data))
    else:
        target.write_bytes(b"changed at the same path")
    assert not batch.candidate_valid(done, identity)


@pytest.mark.parametrize("omitted", ["outcome", "sidecar", "sidecar_input", "implicit_records"])
def test_omitted_declared_stitch_source_never_becomes_reusable_candidate(case, monkeypatch, media_ok, omitted):
    jobs, key, hdir = case
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, []))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    timeline = Path(done["final"]).with_name(Path(done["final"]).name + ".timeline.json")
    rec = batch.read_record(timeline)
    targets = {"outcome": jobs / key / "outcome.mp4",
               "sidecar": jobs / key / "outcome.mp4.stamp.json",
               "sidecar_input": jobs / key / "outcome-background.png",
               "implicit_records": Path(done["source_final"]).parent / "RECORDS.json"}
    del rec["source_sha256"][str(targets[omitted].resolve())]
    batch.write_record(timeline, rec)
    done["source_sha256"] = rec["source_sha256"]
    assert not batch.candidate_valid(done, batch.render_identity(hdir))


def test_legacy_unknown_binding_is_visible_and_never_automatically_remade(case, monkeypatch, media_ok, capsys):
    jobs, key, hdir = case
    calls = []
    monkeypatch.setattr(batch, "run_process", fake_chain(jobs, key, hdir, calls))
    assert batch.render_case(jobs, key, jobs / "work")
    done = batch.read_record(jobs / f"{key}.rendered")
    done["assembly_binding"] = "unknown"
    done.pop("source_sha256")
    batch.write_record(jobs / f"{key}.rendered", done)
    preserved = Path(done["final"]).read_bytes()
    calls.clear()
    assert not batch.candidate_valid(done, batch.render_identity(hdir))
    assert list(batch.pending(jobs)) == []
    assert not batch.render_case(jobs, key, jobs / "work")
    assert calls == [] and Path(done["final"]).read_bytes() == preserved
    assert "original assembly binding unknown" in capsys.readouterr().out
