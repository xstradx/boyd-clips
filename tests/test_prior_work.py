"""One answer to "is this hearing already made?" (prior_work.PriorWork).

2026-09-28: eWsve0icYUk:2284 was rendered again with finished Shorts of it in
out/review; Nathan: "bruh youve already made that short".
"""
import json
from unittest.mock import Mock

import pytest

from boydclips import analyze, pipeline
from boydclips.config import load_config
from boydclips.prior_work import PriorWork
from boydclips.state import Store

VID = "eWsve0icYUk"


def _case(start, end, banger=8, **extra):
    case = {"start_s": float(start), "end_s": float(end), "total_score": banger * 10.0,
            "eligible": True, "proceeding_type": "plea", "audio_quality": 5,
            "banger": {"score": banger, "start_s": start + 5.0, "end_s": start + 30.0},
            "safety": {"safety_pass": True, "safety_rule_violations": []}}
    case.update(extra)
    return case


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "state.db")
    s.add_docket(VID, "docket", "2026-05-21", 9000)
    s.add_docket("otherVideo1", "docket", "2026-06-01", 9000)
    yield s
    s.close()


def _short_folder(review, name, segments=None, finished=True):
    folder = review / name
    folder.mkdir(parents=True)
    if finished:
        (folder / "short.mp4").write_bytes(b"x")
    if segments is not None:
        (folder / "short_plan.json").write_text(json.dumps({"segments": segments}), encoding="utf-8")
    return folder


# ------------------------------------------------------- the 2284 duplicate

def test_a_finished_short_on_disk_blocks_the_hearing_it_was_cut_from(store, tmp_path):
    review = tmp_path / "review"
    _short_folder(review, f"2026-09-06_{VID}_2284_v2short", [[2623.6, 2633.9], [2646.2, 2657.3]])
    _short_folder(review, f"2026-05-21_{VID}_2284_short_only", [[2774.1, 2800.0], [2860.0, 2931.5]])
    _short_folder(review, f"2026-05-21_{VID}_2284_killed-duplicate", finished=False)
    prior = PriorWork(store.conn, review)

    why = prior.block(VID, 2284.0, 3123.0, "2024CR1043")       # the re-scored window
    assert why and "SHORT ON DISK" in why and f"{VID}_2284" in why
    assert prior.block(VID, 2825.36, 2883.36, "")               # the old row of the same hearing
    # negative controls: the next hearing, and a folder with no finished Short
    assert prior.block(VID, 3135.0, 3833.0, "2018 CR11417W") is None
    assert prior.block(VID, 2700.0, 2750.0) is None             # no clips table row, no Short there


def test_a_short_plan_in_clip_seconds_falls_back_to_the_hearing_row(store, tmp_path):
    store.save_case(VID, _case(2284, 3123), 1)
    review = tmp_path / "review"
    _short_folder(review, f"2026-05-21_{VID}_2284_short_only", [[1.0, 40.0]])   # not source seconds
    assert PriorWork(store.conn, review).block(VID, 2900.0, 3000.0)


def test_posted_rejected_and_rendered_each_block(store, tmp_path):
    posted = store.save_case(VID, _case(100, 700, cause_number="2025 CR 005793"), 1)
    store.save_clip(posted, "short", tmp_path / "p.mp4", 50, "t", "", "v")
    store.record_publication(f"{posted}:short", "youtube", "abc", "https://youtu.be/abc", "public")
    rejected = store.save_case(VID, _case(1000, 1600), 1)
    store.record_decision(rejected, "rejected", "bruh youve already made that short")
    made = store.save_case(VID, _case(8340, 9465, cause_number="2023 CR 10327"), 1)
    store.save_clip(made, "longform", tmp_path / "l.mp4", 1000, "t", "", "v")
    prior = PriorWork(store.conn, None)

    assert prior.block(VID, 650.0, 900.0).startswith("POSTED")
    assert prior.block(VID, 1200.0, 1300.0).startswith("REJECTED")
    assert "already made that short" in prior.block(VID, 1200.0, 1300.0)
    assert prior.block(VID, 8929.0, 9469.0, "unknown").startswith("RENDERED")   # re-scored row
    # the same real cause number on another docket is the same case
    assert prior.block("otherVideo1", 10.0, 500.0, "2023-CR-10327").startswith("RENDERED")
    # negative controls: an untouched hearing; "unknown" is not a cause number;
    # windows that only touch do not overlap
    assert prior.block(VID, 2000.0, 2600.0, "2024 CR 55") is None
    assert prior.block("otherVideo1", 10.0, 500.0, "unknown") is None
    assert prior.block(VID, 1600.0, 1700.0) is None


def test_story_ledger_verdicts_block(store):
    from boydclips.stories import StoryLedger
    led = StoryLedger(store.conn)
    led.upsert_story("cause:2026cr05993", selection_eligible=False, review_state="REJECTED",
                     ineligible_reason="short cut wrong")
    led.add_source("cause:2026cr05993", VID, 8566.0, 9438.0, cause_number="2026 CR05993")
    led.upsert_story("window:x", selection_eligible=True)              # still selectable
    led.add_source("window:x", VID, 100.0, 400.0)
    prior = PriorWork(store.conn, None)
    assert prior.block(VID, 9000.0, 9500.0).startswith("REJECTED")
    assert prior.block(VID, 100.0, 400.0) is None


# ------------------------------------------------------ bank, run --case

def test_bank_hides_made_hearings_and_ranks_checked_viable_ones_first(store, tmp_path):
    review = tmp_path / "review"
    store.save_case(VID, _case(2284, 3123, banger=10), 1)
    _short_folder(review, f"2026-09-06_{VID}_2284_v2short", [[2623.6, 2657.3]])
    store.save_case(VID, _case(4000, 4600, banger=9), 1)                          # never checked
    store.save_case(VID, _case(5000, 5600, banger=7,
                               short_viability={"ok": True, "duration_s": 54.0}), 1)
    store.save_case(VID, _case(6000, 6600, banger=10, eligible=False,
                               ineligible_reason="no Short: cannot reach 45 s",
                               short_viability={"ok": False}), 1)
    rows = store.banked_cases(20, PriorWork(store.conn, review))
    assert [r["case_key"] for r in rows] == [f"{VID}:5000", f"{VID}:4000"]
    assert rows[0]["short_viable"] is True and rows[1]["short_viable"] is None


def _pipe(tmp_path, store):
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = load_config()
    pipe.store = store
    pipe.work = tmp_path / "work"
    pipe.out = tmp_path
    pipe._analyzer = Mock()
    return pipe


def test_run_case_refuses_made_work_before_any_transcript_or_download(store, tmp_path, monkeypatch):
    store.save_case(VID, _case(2284, 3123, rubric_version="current"), 1)
    _short_folder(tmp_path / "review", f"2026-05-21_{VID}_2284_short_only", [[2774.1, 2931.5]])
    pipe = _pipe(tmp_path, store)
    fetched = Mock(side_effect=AssertionError("no transcript for made work"))
    monkeypatch.setattr(pipeline, "get_transcript", fetched)
    pipe.produce = Mock(return_value={"review_dir": "review"})

    assert pipe.run_case(f"{VID}:2284") is None
    fetched.assert_not_called()
    pipe.produce.assert_not_called()

    # --revisit-reason reopens it (and produce still sees the reason)
    monkeypatch.setattr(pipeline, "get_transcript", lambda *a, **k: object())
    monkeypatch.setattr(analyze, "current_rubric_version", lambda: "current")
    pipe._apply_bangers = lambda docket, transcript, cases: cases
    assert pipe.run_case(f"{VID}:2284", revisit_reason="Nathan asked for a recut") == {"review_dir": "review"}
    assert pipe._revisit_reason == "Nathan asked for a recut"


def test_produce_gate_refuses_without_reason_and_records_a_reopening(store, tmp_path):
    _short_folder(tmp_path / "review", f"2026-05-21_{VID}_2284_short_only", [[2774.1, 2931.5]])
    pipe = _pipe(tmp_path, store)
    docket = type("D", (), {"video_id": VID})()
    case = {"start_s": 2284.0, "end_s": 3123.0, "cause_number": "2024CR1043"}
    pipe._revisit_reason = None
    with pytest.raises(pipeline.StoryReuseError, match="already made: SHORT ON DISK"):
        pipe._story_memory(docket, case)
    pipe._revisit_reason = "recut asked for"
    pipe._story_memory(docket, case)
    reasons = [r[0] for r in store.conn.execute(
        "SELECT reason FROM story_decisions WHERE decision = 'REVISIT_AUTHORISED'")]
    assert reasons == ["recut asked for"]
    # negative control: a hearing with nothing made passes silently
    pipe._revisit_reason = None
    pipe._story_memory(docket, {"start_s": 3135.0, "end_s": 3833.0})
