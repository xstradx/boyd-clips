"""`boyd cleanup --review`: out/review retention (src/boydclips/retention.py).

Every test builds its own repo layout under tmp_path; nothing reads or
deletes the real out/review.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from boydclips import retention  # noqa: E402

DAY = 86400.0
NOW = time.time()


def _file(path: Path, age_days: float, data: bytes = b"x" * 100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    when = NOW - age_days * DAY
    os.utime(path, (when, when))
    return path


def _render(folder: Path, age_days: float, *, longform: bool = False, token: bytes = b"a") -> dict[str, Path]:
    """A review bundle: finals, intermediates, images and notes, all age_days old."""
    files = {
        "short": _file(folder / "short.mp4", age_days, b"S" * 3000 + token),
        "short_raw": _file(folder / "short_raw.mp4", age_days, b"R" * 2000 + token),
        "vertical": _file(folder / "vertical_source.mp4", age_days, b"V" * 5000 + token),
        "manifest": _file(folder / "manifest.json", age_days, b"{}"),
        "cover": _file(folder / "short_cover.jpg", age_days, b"J" * 50),
        "thumb": _file(folder / "thumbs" / "A.jpg", age_days, b"J" * 60),
        "plan": _file(folder / "short_plan.json", age_days, b"{}"),
    }
    if longform:
        files["longform"] = _file(folder / "longform.mp4", age_days, b"L" * 8000 + token)
    return files


def _plan(root: Path, delivery: list[Path] | None = None, state: str = "", **kw) -> retention.Plan:
    return retention.build_plan(root, now=NOW, delivery_dirs=delivery or [], state_text=state, **kw)


def _paths(plan: retention.Plan, category: str | None = None) -> set[Path]:
    return {i.path for i in plan.items if category in (None, i.category)}


def test_folder_names_parse_into_case_and_tag():
    assert retention.parse_folder("2024-08-12_Pgm0q_csnVY_10740") == ("Pgm0q_csnVY", 10740, "")
    assert retention.parse_folder("2025-06-03_Of3WRJrWw0U_6925_short_only_v18_19s") == ("Of3WRJrWw0U", 6925, "_v18_19s")
    assert retention.parse_folder("2023-08-14_h0UH9b8ymco_6582_short_only") == ("h0UH9b8ymco", 6582, "")
    assert retention.parse_folder("2023-08-14_h0UH9b8ymco_6582_package") == ("h0UH9b8ymco", 6582, "_package")
    assert retention.parse_folder("undated_IPgb02mrhDs_8566") == ("IPgb02mrhDs", 8566, "")
    assert retention.parse_folder("castillo_FINAL") is None
    assert retention.parse_folder("2026-09-22_Porus-package") is None


def test_old_attempt_loses_its_video_but_keeps_thumbnails_and_notes(tmp_path):
    review = tmp_path / "out" / "review"
    main = _render(review / "2026-06-09_X4fifbLpvYs_4400", 10, longform=True)      # named in STATE
    old = _render(review / "2026-06-09_X4fifbLpvYs_4400_b8", 10, longform=True, token=b"b8")
    young = _render(review / "2026-06-09_X4fifbLpvYs_4400_b9", 3, longform=True, token=b"b9")
    plan = _plan(tmp_path, state="render `2026-06-09_X4fifbLpvYs_4400` is on disk")
    attempt = _paths(plan, "attempt")
    assert attempt == {old["short"], old["short_raw"], old["vertical"], old["longform"]}
    assert not _paths(plan) & {old["manifest"], old["cover"], old["thumb"], old["plan"]}
    assert not _paths(plan) & set(young.values()), "a 3-day-old attempt is inside the 7-day window"
    assert not _paths(plan) & set(main.values())


def test_the_ready_file_in_an_attempt_named_folder_is_kept(tmp_path):
    """2026-09-29: the Desktop nurse Short is out/review/..._6925_short_only_v18_19s/short.mp4."""
    review = tmp_path / "out" / "review"
    ready = _render(review / "2025-06-03_Of3WRJrWw0U_6925_short_only_v18_19s", 30, token=b"ready")
    other = _render(review / "2025-06-03_Of3WRJrWw0U_6925_short_only_40s_v1", 30, token=b"other")
    desk = tmp_path / "Desktop" / "BOYD READY 2026-09-29"
    _file(desk / "1 Nurse high - short.mp4", 0, ready["short"].read_bytes())
    plan = _plan(tmp_path, delivery=[desk])
    assert "delivered" in plan.kept["2025-06-03_Of3WRJrWw0U_6925_short_only_v18_19s"]
    assert not _paths(plan, "attempt") & set(ready.values())
    assert other["short"] in _paths(plan, "attempt")


def test_a_long_form_copied_into_every_attempt_protects_only_the_folder_it_was_delivered_as(tmp_path):
    review = tmp_path / "out" / "review"
    same = b"L" * 8000 + b"same"
    main = review / "2024-08-19_X6UHdjrHx0c_6317"
    _file(main / "longform.mp4", 10, same)
    b8 = _file(review / "2024-08-19_X6UHdjrHx0c_6317_b8" / "longform.mp4", 10, same)
    desk = tmp_path / "Desktop" / "BOYD TODAY"
    _file(desk / "2024-08-19_X6UHdjrHx0c_6317" / "longform.mp4", 0, same)
    plan = _plan(tmp_path, delivery=[desk])
    assert "2024-08-19_X6UHdjrHx0c_6317" in plan.kept
    assert "2024-08-19_X6UHdjrHx0c_6317_b8" not in plan.kept
    assert b8 in _paths(plan, "attempt")


def test_posted_folders_and_cases_are_kept_whole(tmp_path):
    review = tmp_path / "out" / "review"
    reg_folder = _render(review / "2026-05-04_mvGmUbuS0sU_6650", 30, longform=True)
    torres = _render(review / "2026-07-16_GUOzwzGiPYU_4661", 30, longform=True)      # key says 4669.6
    nurse = _render(review / "2025-06-03_Of3WRJrWw0U_6925_short_only", 30)
    source = _render(review / "2026-09-14_Y3UGSc7Cx3Q_7723", 30, longform=True)
    pkg = review / "2026-09-21_Moore-final-package"
    _file(pkg / "package.json", 30, json.dumps({"case_key": "Y3UGSc7Cx3Q:7723"}).encode())
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "posted_videos.json").write_text(json.dumps({"videos": {
        "f9M1gD41vMw": {"kind": "short", "folder": "2026-05-04_mvGmUbuS0sU_6650"},
        "irWd-f4jK-M": {"kind": "short", "case_key": "GUOzwzGiPYU:4669.6"},
        "wG49Nlf1pdo": {"kind": "short", "folder": "2026-09-21_Moore-final-package"},
    }}), encoding="utf-8")
    state = ("- 2026-09-29 SCHEDULED: nurse Short Of3WRJrWw0U:6925, video mgGRdGq9j2M\n"
             "- SENT (not posted): crowbar 2ke8yWbgfnk:5258\n")
    plan = _plan(tmp_path, state=state)
    for name in ("2026-05-04_mvGmUbuS0sU_6650", "2026-07-16_GUOzwzGiPYU_4661",
                 "2025-06-03_Of3WRJrWw0U_6925_short_only", "2026-09-14_Y3UGSc7Cx3Q_7723"):
        assert name in plan.kept, name
    kept_media = {reg_folder["short"], reg_folder["longform"], torres["longform"], nurse["short"],
                  source["longform"], source["vertical"]}
    assert not _paths(plan, "stale") & kept_media
    # "(not posted)" is not a posting: that docket keeps the short work window
    _, keys = retention.posted_references(tmp_path, state)
    assert ("2ke8yWbgfnk", 5258) not in keys and ("Of3WRJrWw0U", 6925) in keys


def test_named_in_state_or_referenced_by_code_is_kept_and_unnamed_old_main_folder_is_stale(tmp_path):
    review = tmp_path / "out" / "review"
    named = _render(review / "2023-08-14_h0UH9b8ymco_2000_b12", 20, longform=True)
    spec = _render(review / "2026-09-10_CqAKrxLobT0_6499", 20, longform=True)
    case_in_state = _render(review / "2024-12-10_W62cPKxSFt8_4616_short_only", 20)
    stale = _render(review / "2026-05-13_4zkUTUavW4I_116", 40, longform=True)
    prefix_only = _render(review / "2023-08-14_h0UH9b8ymco_2000", 20, longform=True, token=b"p")
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "bench.py").write_text('SPECIMENS = [{"dir": "2026-09-10_CqAKrxLobT0_6499"}]',
                                                 encoding="utf-8")
    plan = _plan(tmp_path, state="`2023-08-14_h0UH9b8ymco_2000_b12` held; #2 W62cPKxSFt8:4616 blocked")
    assert plan.kept["2023-08-14_h0UH9b8ymco_2000_b12"] == "named in STATE.md"
    assert plan.kept["2026-09-10_CqAKrxLobT0_6499"] == "referenced by tools/bench.py"
    assert "2024-12-10_W62cPKxSFt8_4616_short_only" in plan.kept
    assert "2023-08-14_h0UH9b8ymco_2000" not in plan.kept, "a longer name mentioned is not this one"
    stale_paths = _paths(plan, "stale")
    assert {stale["longform"], stale["short"], prefix_only["longform"]} <= stale_paths
    assert not stale_paths & (set(named.values()) | set(spec.values()) | set(case_in_state.values()))
    assert stale["cover"] not in _paths(plan) and stale["manifest"] not in _paths(plan)


def test_intermediates_age_out_of_any_folder_but_finals_never_do(tmp_path):
    review = tmp_path / "out" / "review"
    posted = _render(review / "2024-07-30_jdzBCVXENUk_3840", 20, longform=True)
    _file(posted["short"].parent / "short_1x.mp4", 20, b"1" * 900)
    fresh = _render(review / "2026-09-22_2ke8yWbgfnk_5258", 5, longform=True)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "posted_videos.json").write_text(json.dumps({"videos": {
        "69cPhCx65FY": {"folder": "2024-07-30_jdzBCVXENUk_3840"}}}), encoding="utf-8")
    plan = _plan(tmp_path, state="crowbar 2ke8yWbgfnk:5258")
    inter = _paths(plan, "intermediate")
    assert inter == {posted["short_raw"], posted["vertical"], posted["short"].parent / "short_1x.mp4"}
    assert not _paths(plan) & {posted["short"], posted["longform"], posted["manifest"], posted["cover"]}
    assert not _paths(plan) & set(fresh.values())


def test_nothing_touched_in_the_last_hours_is_planned_whatever_the_limits(tmp_path):
    review = tmp_path / "out" / "review"
    busy = _render(review / "2025-06-03_Of3WRJrWw0U_6925_short_only_shorthook", 0.05)
    plan = _plan(tmp_path, attempt_days=0, intermediate_days=0)
    assert "touched" in plan.kept["2025-06-03_Of3WRJrWw0U_6925_short_only_shorthook"]
    assert not _paths(plan) & set(busy.values())


def test_superseded_subfolders_go_even_inside_a_kept_folder_and_packaging_folders_stay(tmp_path):
    review = tmp_path / "out" / "review"
    main = _render(review / "2026-09-08_IDGfe1rPUQo_6130", 15, longform=True)
    recut = _file(review / "2026-09-08_IDGfe1rPUQo_6130" / "superseded_recut_20260913-230648" / "short.mp4",
                  15, b"Q" * 700)
    recut_note = _file(recut.parent / "manifest.json", 15, b"{}")
    pkg = _file(review / "2023-08-14_h0UH9b8ymco_6582_package" / "A.jpg", 40, b"J" * 40)
    pkg_vid = _file(review / "2023-08-14_h0UH9b8ymco_6582_package" / "preview.mp4", 40, b"P" * 400)
    plan = _plan(tmp_path, state="`2026-09-08_IDGfe1rPUQo_6130` public")
    assert recut in _paths(plan, "attempt")
    assert recut_note not in _paths(plan)
    assert not _paths(plan) & {main["short"], main["longform"], pkg, pkg_vid}


def test_work_sections_go_once_their_case_is_rendered(tmp_path):
    review, work = tmp_path / "out" / "review", tmp_path / "work"
    _render(review / "2026-06-09_X4fifbLpvYs_6608", 3, longform=True)
    w = work / "X4fifbLpvYs"
    done = _file(w / "X4fifbLpvYs_6608_6584.00-7200.00.mp4", 2, b"D" * 600)
    pending = _file(w / "X4fifbLpvYs_9000_8980.00-9400.00.mp4", 2, b"P" * 600)
    full = _file(w / "X4fifbLpvYs.full.mp4", 2, b"F" * 900)
    part = _file(w / "X4fifbLpvYs_9000.dl-1-ab.mp4.part", 2, b"p" * 50)
    fresh = _file(w / "X4fifbLpvYs_6608_6584.00-7200.00.m4a", 0.1, b"a" * 50)
    transcript = _file(w / "X4fifbLpvYs.transcript.json", 90, b"{}")
    asr_old = _file(w / "asr" / "X4fifbLpvYs_6600-7200_large-v3.json", 40, b"{}")
    asr_new = _file(w / "asr" / "X4fifbLpvYs_6600-7300_large-v3.json", 5, b"{}")
    # a posted docket keeps its section for retention.posted_days
    _render(review / "2023-08-14_h0UH9b8ymco_6582_short_only", 3)
    posted_sec = _file(work / "h0UH9b8ymco" / "h0UH9b8ymco_6582_6560.00-7000.00.mp4", 2, b"H" * 600)
    plan = _plan(tmp_path, state="- PUBLISHED public: handcuffs h0UH9b8ymco:6582")
    got = _paths(plan, "work")
    assert {done, part, asr_old} <= got
    assert not got & {pending, full, fresh, transcript, asr_new, posted_sec}
    # once the other case is rendered too, the full docket download goes
    _render(review / "2026-06-09_X4fifbLpvYs_9000", 3)
    assert {full, pending} <= _paths(_plan(tmp_path), "work")


def test_apply_removes_exactly_the_plan_and_skips_a_file_that_changed(tmp_path):
    review = tmp_path / "out" / "review"
    old = _render(review / "2026-04-27_JgvW7oCQxuI_6698", 40, longform=True)
    plan = _plan(tmp_path)
    planned = _paths(plan)
    assert old["longform"] in planned
    old["vertical"].write_bytes(b"V" * 10)          # rewritten since the plan was made
    removed, freed, errors = retention.apply(plan, tmp_path, now=NOW)
    assert not old["longform"].exists() and not old["short"].exists()
    assert old["vertical"].exists() and any("changed" in e for e in errors)
    for keep in ("manifest", "cover", "thumb", "plan"):
        assert old[keep].exists(), keep
    assert removed == len(planned) - 1
    receipts = list((tmp_path / "logs").glob("cleanup_review_*.tsv"))
    assert len(receipts) == 1 and str(old["longform"]) in receipts[0].read_text(encoding="utf-8")


def test_cli_dry_run_deletes_nothing(tmp_path, monkeypatch, capsys):
    from boydclips import cli
    monkeypatch.setattr(retention, "default_delivery_dirs", lambda: [])
    old = _render(tmp_path / "out" / "review" / "2026-04-27_JgvW7oCQxuI_6698", 40, longform=True)
    args = cli.build_parser().parse_args(["cleanup", "--review", "--dry-run", "--root", str(tmp_path)])
    assert args.func(args) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "stale" in out and "JgvW7oCQxuI_6698" in out
    assert all(p.exists() for p in old.values())
    assert not (tmp_path / "logs").exists()
    bad = cli.build_parser().parse_args(["cleanup", "--apply"])
    assert bad.func(bad) == 2, "--apply without --review must not run the work/ sweep silently"
