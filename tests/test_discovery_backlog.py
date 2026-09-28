"""Discovery works a backlog, logs every skip, and drops jury-trial streams.

The listing fixture is the channel's real /streams listing recorded once on
2026-09-28 (40 rows, yt-dlp --flat-playlist). The store fixture is the state DB
rows for those ids on the same day. Nothing here touches the network.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import discover, pipeline  # noqa: E402
from boydclips.state import Store  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "discovery"
TODAY = date(2026, 9, 28)

# The twelve streams 2026-09-17..25 that were never stored (audit 2026-09-28).
NEW_0917_0925 = {
    "Wk9Yre9Cfc0", "oA94a0pW5yI", "d4mMB89SK6U", "JY_re2d31i4", "-iIZGZZw4WU",
    "aI8GLUUI05Q", "nxgzLkjb38Y", "2ke8yWbgfnk", "g1Vi3U9c710", "ymgR_-TNu0s",
    "1DmQCY4PYBY", "OnIWJKxsus0",
}
JURY_ONLY = {"Wk9Yre9Cfc0", "-iIZGZZw4WU"}
DOCKET_AND_JURY = {"oA94a0pW5yI", "d4mMB89SK6U", "aI8GLUUI05Q", "g1Vi3U9c710"}


def _listing() -> list[discover.Docket]:
    return discover.parse_listing(
        (FIXTURES / "listing_2026-09-28.tsv").read_text(encoding="utf-8"))


def _store_fixture() -> dict:
    return json.loads((FIXTURES / "store_2026-09-28.json").read_text(encoding="utf-8"))


def _no_network(video_id: str) -> str:
    raise AssertionError(f"resolve_date called for {video_id}: it is below the floor")


def _plan(**overrides) -> discover.DiscoveryPlan:
    store = _store_fixture()
    kwargs = dict(
        statuses={vid: row["status"] for vid, row in store["dockets"].items()},
        floor_date=store["newest_analysed_docket_date"],
        min_duration_s=900, max_streams=20, max_days=30, today=TODAY,
        resolve_date=_no_network,
    )
    kwargs.update(overrides)
    return discover.plan_backlog(_listing(), **kwargs)


# ------------------------------------------------------------ the real listing


def test_backlog_keeps_every_docket_stream_since_the_floor_and_drops_only_jury_only():
    plan = _plan()
    kept = {d.video_id for d in plan.kept}
    assert plan.floor_date == "2026-09-14"
    # Every 09-17..09-25 stream is kept except the two that are only a jury trial.
    assert NEW_0917_0925 - JURY_ONLY <= kept
    assert not (JURY_ONLY & kept)
    # Stored but never analysed on/after the floor: back in the backlog.
    assert {"KzBK4BrtzOU", "5C7tH8UVWPk", "jbZacaWyGWc"} <= kept
    assert len(kept) == 13


def test_old_four_day_cutoff_would_have_lost_them():
    """Negative control: the retired rule (max_age_days=4 on 2026-09-28) kept
    four of the twelve. The backlog keeps ten (the other two are jury only)."""
    old_rule = [d for d in _listing()
                if d.video_id in NEW_0917_0925 and d.docket_date >= "2026-09-24"]
    assert len(old_rule) == 4
    kept_new = [d for d in _plan().kept if d.video_id in NEW_0917_0925]
    assert len(kept_new) == 10
    assert min(d.docket_date for d in kept_new) == "2026-09-17"


def test_every_listed_stream_is_kept_or_skipped_with_a_reason():
    plan = _plan()
    assert len(plan.kept) + len(plan.skipped) == plan.listed == 40
    assert all(reason.strip() for _, reason in plan.skipped)
    reasons = {d.video_id: why for d, why in plan.skipped}
    for vid in JURY_ONLY:
        assert "jury trial" in reasons[vid] and "always drop" in reasons[vid]
    assert reasons["Y3UGSc7Cx3Q"].startswith("already analysed")
    assert reasons["IDGfe1rPUQo"].startswith("finished")
    assert reasons["4gCtCP81f6o"].startswith("too short")
    # The 08-24..09-03 streams were never stored either: skipped, but loudly.
    assert "before the backlog floor 2026-09-14" in reasons["9TQcWf_XA_Q"]
    # "THURS. AUG. 13" has no year; the listing order places it below the
    # floor, so no metadata request is made for it (_no_network).
    assert "undated" in reasons["IPgb02mrhDs"] or "finished" in reasons["IPgb02mrhDs"]
    report = "\n".join(plan.report())
    for d, why in plan.skipped:
        assert d.video_id in report and why in report


def test_docket_plus_jury_streams_are_kept_and_flagged():
    plan = _plan()
    by_id = {d.video_id: d for d in plan.kept}
    for vid in DOCKET_AND_JURY:
        assert by_id[vid].stream_kind == discover.STREAM_DOCKET_AND_JURY
        assert by_id[vid].has_jury_trial
    report = "\n".join(plan.report())
    assert report.count("FLAG: docket + jury trial") == len(DOCKET_AND_JURY)
    # Negative control: an ordinary docket is not flagged.
    assert by_id["JY_re2d31i4"].stream_kind == discover.STREAM_DOCKET
    assert not by_id["JY_re2d31i4"].has_jury_trial


def test_kept_streams_run_oldest_first_morning_before_afternoon():
    kept = _plan().kept
    order = [(d.docket_date, discover.SESSION_ORDER[d.session]) for d in kept]
    assert order == sorted(order)
    assert [d.video_id for d in kept[:2]] == ["jbZacaWyGWc", "5C7tH8UVWPk"]


def test_backlog_bound_defers_the_newest_and_keeps_the_oldest():
    plan = _plan(max_streams=3)
    assert [d.video_id for d in plan.kept] == ["jbZacaWyGWc", "5C7tH8UVWPk", "KzBK4BrtzOU"]
    deferred = [d for d, why in plan.skipped if why.startswith("deferred")]
    assert len(deferred) == 10
    assert all(d.docket_date >= "2026-09-15" for d in deferred)


def test_max_days_window_is_an_outer_bound_and_is_logged():
    plan = _plan(max_days=7)          # window starts 2026-09-21
    kept = {d.docket_date for d in plan.kept}
    assert min(kept) == "2026-09-21"
    assert any("7-day backlog window" in why for _, why in plan.skipped)


def test_listing_that_does_not_reach_the_floor_leaves_a_note():
    plan = discover.plan_backlog(_listing()[:5], statuses={}, floor_date="2026-09-14",
                                 min_duration_s=900, max_streams=20, max_days=30,
                                 today=TODAY)
    assert any("raise source.scan_depth" in note for note in plan.notes)
    full = _plan()
    assert not any("scan_depth" in note for note in full.notes)


# ------------------------------------------------------------- title parsing


@pytest.mark.parametrize("title, session, kind", [
    ("FRI., SEPT 25, 2026/JUDGE STEPHANIE BOYD/187TH DIST COURT/MORN DOC & JURY: STATE VS CORTEZ PART 4",
     "morning", discover.STREAM_DOCKET_AND_JURY),
    ("MON, SEPT 21, 2026/JUDGE STEPHANIE BOYD/187TH DIST COURT/AFT DOC & JURY TRIAL:  STATE CORTEZ PART 1",
     "afternoon", discover.STREAM_DOCKET_AND_JURY),
    ("FRI., SEPT 25, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/JURY: STATE VS CORTEZ PART 6",
     "jury", discover.STREAM_JURY_TRIAL),
    ("THURS., AUG 13, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/AFTER DOC",
     "afternoon", discover.STREAM_DOCKET),
    ("MON., SEPT 14, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/AFTERNOON",
     "afternoon", discover.STREAM_DOCKET),
    ("TUES., AUG 4, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/MORNING DOCKET",
     "morning", discover.STREAM_DOCKET),
    # A trial part whose title never says jury stays a trial on its own...
    ("WED., SEPT 23, 2026/JUDGE STEPHANIE BOYD/187TH DISTRICT COURT/STATE VS CORTEZ PART 3",
     "trial", discover.STREAM_TRIAL),
    # ...and a title that names nothing is still "unknown" (negative control).
    ("Judge Boyd's Zoom Meeting", "unknown", discover.STREAM_UNKNOWN),
])
def test_session_and_stream_kind_from_the_title(title, session, kind):
    assert discover.parse_session(title) == session
    assert discover.classify_stream(title) == kind


def test_an_unlabelled_trial_part_is_a_jury_trial_when_the_listing_says_so():
    listing = "\n".join([
        "a\tWED., SEPT 23, 2026/X/187TH/STATE VS CORTEZ PART 3\t10875\twas_live",
        "b\tTHURS., SEPT 24, 2026/X/187TH/AFTERNOON DOCKET & STATE VS CORTEZ PART 4\t10458\twas_live",
        "c\tFRI., SEPT 25, 2026/X/187TH/JURY: STATE VS CORTEZ PART 6\t8404\twas_live",
        "d\tFRI., SEPT 25, 2026/X/187TH/STATE VS SMITH PART 1\t8404\twas_live",
    ])
    kinds = {d.video_id: (d.stream_kind, d.session) for d in discover.parse_listing(listing)}
    assert kinds["a"] == (discover.STREAM_JURY_TRIAL, "jury")
    assert kinds["b"] == (discover.STREAM_DOCKET_AND_JURY, "afternoon")
    assert kinds["c"] == (discover.STREAM_JURY_TRIAL, "jury")
    # Nobody called Smith's trial a jury trial: kept as a flagged trial part.
    assert kinds["d"] == (discover.STREAM_TRIAL, "trial")
    plan = discover.plan_backlog(discover.parse_listing(listing), statuses={}, floor_date="",
                                 min_duration_s=900, max_streams=20, max_days=30,
                                 today=TODAY)
    assert {d.video_id for d in plan.kept} == {"b", "d"}
    assert "FLAG: trial part" in "\n".join(plan.report())


def test_three_column_listing_still_parses():
    rows = discover.parse_listing("aaa\tTUES., AUG 4, 2026/X/MORNING DOCKET\t3600")
    assert [(d.video_id, d.live_status, d.session) for d in rows] == [("aaa", "", "morning")]


def test_unfinished_live_stream_is_skipped_with_its_reason():
    listing = discover.parse_listing(
        "live\tMON., SEPT 28, 2026/X/MORNING DOCKET\t0\tis_live\n"
        "done\tMON., SEPT 28, 2026/X/AFTERNOON DOCKET\t5000\twas_live")
    plan = discover.plan_backlog(listing, statuses={}, floor_date="2026-09-25",
                                 min_duration_s=900, max_streams=20, max_days=30, today=TODAY)
    assert [d.video_id for d in plan.kept] == ["done"]
    assert "live_status is_live" in plan.skipped[0][1]


def test_undated_stream_above_the_floor_is_dated_by_one_lookup():
    listing = discover.parse_listing(
        "new\tJudge Boyd's Zoom Meeting\t5000\twas_live\n"
        "dated\tMON., SEPT 21, 2026/X/MORNING DOCKET\t5000\twas_live\n"
        "old\tJudge Boyd's Zoom Meeting\t5000\twas_live")
    asked: list[str] = []

    def lookup(video_id: str) -> str:
        asked.append(video_id)
        return "2026-09-26"

    plan = discover.plan_backlog(listing, statuses={}, floor_date="2026-09-22",
                                 min_duration_s=900, max_streams=20, max_days=30,
                                 today=TODAY, resolve_date=lookup)
    assert asked == ["new"]                     # "old" sits below a pre-floor stream
    assert [d.video_id for d in plan.kept] == ["new"]
    assert plan.kept[0].docket_date == "2026-09-26"


# ------------------------------------------------------- the pipeline wiring


def _pipe(tmp_path, cfg_values: dict) -> pipeline.Pipeline:
    pipe = object.__new__(pipeline.Pipeline)
    pipe.store = Store(tmp_path / "state.db")
    pipe.cfg = SimpleNamespace(
        get=lambda key, default=None: cfg_values.get(key, default),
        require=lambda key: cfg_values[key])
    return pipe


def test_floor_is_the_newest_analysed_docket_not_the_newest_stored(tmp_path):
    pipe = _pipe(tmp_path, {})
    for vid, day, status in [("a", "2026-09-08", "complete"), ("b", "2026-09-14", "analyzed"),
                             ("c", "2026-09-15", "discovered"), ("d", "2026-09-16", "error"),
                             ("e", "2026-09-10", "no_eligible_cases")]:
        pipe.store.add_docket(vid, "t", day, 3600)
        pipe.store.mark_docket(vid, status)
    assert pipe._backlog_floor() == "2026-09-14"
    pipe.cfg = SimpleNamespace(get=lambda key, default=None:
                               "2026-08-24" if key == "source.backlog_from" else default)
    assert pipe._backlog_floor() == "2026-08-24"
    pipe.store.close()


def test_pipeline_discover_stores_the_backlog_and_logs_every_skip(tmp_path, monkeypatch, caplog):
    # backlog_max_days 0 = no outer window, so the recorded listing does not age
    # out of the test as the calendar moves on.
    pipe = _pipe(tmp_path, {"source.channel_url": "https://example.invalid/streams",
                            "source.scan_depth": 40, "source.min_duration_s": 900,
                            "source.backlog_max_streams": 20, "source.backlog_max_days": 0})
    fixture = _store_fixture()
    for vid, row in fixture["dockets"].items():
        pipe.store.add_docket(vid, row["title"], row["docket_date"], row["duration_s"])
        pipe.store.mark_docket(vid, row["status"])
    monkeypatch.setattr(discover, "configure_ytdlp", lambda *a, **k: "yt-dlp")
    monkeypatch.setattr(discover, "list_recent", lambda url, depth, **k: _listing())
    monkeypatch.setattr(discover, "fetch_upload_date", _no_network)
    with caplog.at_level(logging.INFO, logger="boydclips"):
        kept = pipe.discover()
    assert {d.video_id for d in kept} >= NEW_0917_0925 - JURY_ONLY
    for d in kept:
        assert pipe.store.seen_docket(d.video_id)
    for vid in JURY_ONLY:
        assert not pipe.store.seen_docket(vid)
        assert any(vid in r.message and "jury trial" in r.message for r in caplog.records)
    assert sum("skip " in r.message for r in caplog.records) == 40 - len(kept)
    pipe.store.close()


# ----------------------------------------------------------------- yt-dlp


def test_configured_ytdlp_must_exist(tmp_path):
    with pytest.raises(RuntimeError, match="does not exist"):
        discover.resolve_ytdlp(str(tmp_path / "missing" / "yt-dlp.exe"))
    binary = tmp_path / "yt-dlp.exe"
    binary.write_bytes(b"")
    assert discover.resolve_ytdlp(str(binary)) == str(binary.resolve())


def test_unconfigured_ytdlp_prefers_the_interpreters_own(tmp_path, monkeypatch):
    own = tmp_path / "scripts"
    own.mkdir()
    (own / "yt-dlp.exe").write_bytes(b"")
    elsewhere = tmp_path / "elsewhere" / "yt-dlp.exe"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"")
    monkeypatch.setattr(discover.sysconfig, "get_path", lambda name: str(own))
    monkeypatch.setattr(discover.shutil, "which", lambda name: str(elsewhere))
    assert discover.resolve_ytdlp(None) == str((own / "yt-dlp.exe").resolve())
    # Negative control: no interpreter copy -> the PATH one, never nothing.
    monkeypatch.setattr(discover.sysconfig, "get_path", lambda name: str(tmp_path / "none"))
    assert discover.resolve_ytdlp(None) == str(elsewhere.resolve())


def test_configure_pins_path_so_bare_calls_run_the_same_binary(tmp_path, monkeypatch):
    chosen = tmp_path / "chosen" / "yt-dlp.exe"
    chosen.parent.mkdir()
    chosen.write_bytes(b"")
    monkeypatch.setenv("PATH", str(tmp_path / "other") + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(discover.shutil, "which", lambda name: str(tmp_path / "other" / "yt-dlp.exe"))
    monkeypatch.setattr(discover, "_ytdlp_configured", None)
    monkeypatch.setattr(discover, "_ytdlp_resolved", None)
    assert discover.configure_ytdlp(str(chosen)) == str(chosen.resolve())
    assert os.environ["PATH"].split(os.pathsep)[0] == str(chosen.parent.resolve())
    assert discover._ytdlp_resolved == str(chosen.resolve())
    # A configured binary that vanished raises on use instead of silently
    # falling back to whichever one PATH offers.
    with pytest.raises(RuntimeError, match="does not exist"):
        discover.configure_ytdlp(str(tmp_path / "gone" / "yt-dlp.exe"))
    with pytest.raises(RuntimeError, match="does not exist"):
        discover.ytdlp_binary()


def test_pipeline_init_pins_ytdlp_for_every_entry_point(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(discover, "configure_ytdlp", lambda configured, **k: calls.append(configured))
    from boydclips.config import load_config
    cfg = load_config()
    values = dict(cfg._data)
    values["paths"] = {**values["paths"], "state_db": str(tmp_path / "s.db"),
                       "work": str(tmp_path / "w"), "out": str(tmp_path / "o")}
    pipe = pipeline.Pipeline(type(cfg)(values))
    assert calls == [cfg.get("source.yt_dlp")]
    pipe.close()
