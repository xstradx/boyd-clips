"""The house-style long-form glue (spec/HOUSE_EDIT.md): `boyd house` parsing and house-folder resolution,
run_chunks passing --plan through to every renderer stage, and the pipeline hook that plans (never renders) and
never takes the Short down. No tool really runs here: subprocess and the steps are mocked."""
from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.usefixtures("source_selection_passes")  # produce() tests after the selection gate

from boydclips import cli, house, longform, pipeline

ROOT = Path(__file__).resolve().parents[1]
VID = "2025-06-03_Of3WRJrWw0U_6925"


# ---------------------------------------------------------------- house-folder resolution
@pytest.mark.parametrize("name", [VID, f"{VID}_short_only", f"{VID}_short_only_40s_v1", f"{VID}_package",
                                  f"{VID}_house", f"{VID}_lf_thumbs"])
def test_house_dir_is_the_sibling_named_by_date_vid_start(tmp_path, name):
    assert house.house_dir(tmp_path / name) == tmp_path.resolve() / f"{VID}_house"


def test_house_dir_handles_underscores_in_the_video_id_and_undated_folders(tmp_path):
    assert house.house_dir(tmp_path / "2025-01-01_ab_12_cdefg_100_short_only").name == "2025-01-01_ab_12_cdefg_100_house"
    assert house.house_dir(tmp_path / "undated_Of3WRJrWw0U_42").name == "undated_Of3WRJrWw0U_42_house"
    assert house.house_dir(tmp_path / "2026-09-28_vid_100").name == "2026-09-28_vid_100_house"   # test ids


def test_house_dir_refuses_a_folder_that_is_not_a_case(tmp_path):
    with pytest.raises(ValueError, match="not a case folder"):
        house.house_dir(tmp_path / "2026-09-21_Moore-final-package")
    assert house.house_dir(tmp_path / "custom_house") == (tmp_path / "custom_house").resolve()


# ---------------------------------------------------------------- argument parsing
def test_parser_house_defaults_to_all_and_takes_stage_and_out():
    a = cli.build_parser().parse_args(["house", "out/review/x"])
    assert a.func is cli.cmd_house and a.stage == "all" and a.out is None and a.dir == "out/review/x"
    a = cli.build_parser().parse_args(["house", "d", "--stage", "render", "--out", "cli_test.mp4"])
    assert (a.stage, a.out) == ("render", "cli_test.mp4")


def test_parser_refuses_an_unknown_stage(capsys):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["house", "d", "--stage", "publish"])


# ---------------------------------------------------------------- cmd_house
def _steps(monkeypatch, fail=None, make_out=True, rc=1):
    calls = []

    def run_step(step, cmd, log_path=None):
        calls.append((step, cmd))
        if step == fail:
            raise house.HouseStepError(step, rc, cmd)
        if step == "chunks" and make_out:
            plan = Path(cmd[cmd.index("--plan") + 1])
            (plan.parent / cmd[cmd.index("--out") + 1]).write_bytes(b"mp4")
    monkeypatch.setattr(house, "run_step", run_step)
    monkeypatch.setattr(house, "media_stats", lambda p: {"duration_s": 1234.5, "integrated_lufs": -14.1,
                                                         "lra_lu": 6.0, "true_peak_dbtp": -1.6})
    return calls


def _case_dirs(tmp_path, plan=True):
    review = tmp_path / f"{VID}_short_only"
    review.mkdir()
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    if plan:
        (hdir / "EDIT_PLAN.json").write_text("{}", encoding="utf-8")
    return review, hdir


def test_all_is_prep_plus_plan_and_stops_before_render(tmp_path, monkeypatch, capsys):
    review, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(review), "--stage", "all"]) == 0
    assert [c[0] for c in calls] == ["prep", "plan"]
    assert calls[0][1][1:] == [str(ROOT / "tools" / "house_prep.py"), str(review.resolve())]
    assert calls[1][1][1:] == [str(ROOT / "tools" / "house_plan.py"), str(hdir.resolve())]
    out = capsys.readouterr().out
    assert "NOT rendered" in out and "PLAN_REVIEW.txt" in out and "--stage render" in out


def test_render_runs_intro_layers_chunks_and_reports_the_file(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(hdir), "--stage", "render", "--out", "cli_test.mp4"]) == 0
    plan = str(hdir.resolve() / "EDIT_PLAN.json")
    assert [c[0] for c in calls] == ["check", "tilecache", "preflight", "intro", "layers", "chunks", "watch"]
    assert calls[0][1][1:] == [str(ROOT / "tools" / "house_plan.py"), str(hdir.resolve()), "--check"]
    assert calls[1][1][1:] == [str(ROOT / "tools" / "house_prep.py"), str(hdir.resolve()), "--tilecache-only",
                               "--plan", plan]                                          # after the plan (2026-10-08)
    assert calls[2][1][1:] == [str(ROOT / "research" / "longform_style" / "run_chunks.py"),
                               str(ROOT / "tools" / "house_longform.py"), "--plan", plan, "--out", "cli_test.mp4",
                               "--preflight"]
    assert calls[3][1][1:] == [str(ROOT / "tools" / "house_intro.py"), "--plan", plan]     # no spend without approval
    assert calls[4][1][1:] == [str(ROOT / "tools" / "house_longform.py"), "layers", "--plan", plan]
    assert calls[5][1][1:] == [str(ROOT / "research" / "longform_style" / "run_chunks.py"),
                               str(ROOT / "tools" / "house_longform.py"), "--plan", plan, "--out", "cli_test.mp4"]
    assert calls[6][1][1:] == [str(ROOT / "tools" / "house_watch.py"), str(hdir.resolve()),
                               "--video", str(hdir.resolve() / "cli_test.mp4")]               # the finished file
    out = capsys.readouterr().out
    assert str(hdir.resolve() / "cli_test.mp4") in out and "1234.5 s" in out and "-14.1 LUFS" in out
    assert "Watch-back: SHIP" in out


def test_render_defaults_to_house_longform_mp4(tmp_path, monkeypatch):
    _, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 0
    assert [c for c in calls if c[0] == "chunks"][0][1][-2:] == ["--out", "house_longform.mp4"]


def test_render_without_a_plan_refuses_and_runs_nothing(tmp_path, monkeypatch, capsys):
    review, _ = _case_dirs(tmp_path, plan=False)
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(review), "--stage", "render"]) == 2
    assert calls == [] and "EDIT_PLAN.json" in capsys.readouterr().out


def test_a_failing_step_is_named_and_stops_the_chain(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch, fail="layers", rc=3)
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 1
    assert [c[0] for c in calls] == ["check", "tilecache", "preflight", "intro", "layers"]
    assert "step 'layers' failed (exit 3)" in capsys.readouterr().out


def test_plan_with_blockers_returns_3_and_points_at_the_review(tmp_path, monkeypatch, capsys):
    """tools/house_plan.py exit 3 = plan written, BLOCKERS listed at the top of PLAN_REVIEW.txt."""
    review, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch, fail="plan", rc=3)
    assert cli.main(["house", str(review), "--stage", "all"]) == 3
    assert [c[0] for c in calls] == ["prep", "plan"]
    out = capsys.readouterr().out
    assert "step 'plan' failed (exit 3)" in out and "BLOCKERS remain" in out and "NOT rendered" not in out


def test_prep_refusal_is_printed(tmp_path, monkeypatch, capsys):
    review, hdir = _case_dirs(tmp_path)
    (hdir / "PREP.json").write_text(json.dumps({"ok": False, "refusal": "tiles: not a Zoom 2-up"}), encoding="utf-8")
    _steps(monkeypatch, fail="prep", rc=2)
    assert cli.main(["house", str(review), "--stage", "prep"]) == 1
    assert "refused this case (nothing is guessed): tiles: not a Zoom 2-up" in capsys.readouterr().out


def test_a_render_that_leaves_no_file_is_a_failure(tmp_path, monkeypatch):
    _, hdir = _case_dirs(tmp_path)
    _steps(monkeypatch, make_out=False)
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 1


def test_out_must_be_a_bare_mp4_name(tmp_path, monkeypatch):
    _, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(hdir), "--stage", "render", "--out", "sub/x.mp4"]) == 2
    assert calls == []


def test_prep_needs_an_existing_folder_and_a_case_name(tmp_path, monkeypatch):
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(tmp_path / f"{VID}_short_only"), "--stage", "prep"]) == 2
    assert cli.main(["house", str(tmp_path), "--stage", "prep"]) == 2        # tmp dir name is not a case
    assert calls == []


def test_run_step_raises_with_the_step_named_and_runs_from_the_repo_root(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(cmd, 5)
    monkeypatch.setattr(house, "run_process", fake_run)
    with pytest.raises(house.HouseStepError, match=r"'plan' failed \(exit 5\)"):
        house.run_step("plan", ["python", "x.py"])
    assert seen["cwd"] == str(ROOT)
    monkeypatch.setattr(house, "run_process", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0))
    house.run_step("plan", ["python", "x.py"])                              # exit 0: no raise


# ---------------------------------------------------------------- run_chunks
def _run_chunks():
    spec = importlib.util.spec_from_file_location("run_chunks_under_test",
                                                  ROOT / "research" / "longform_style" / "run_chunks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HOUSE_PLAN_OUT = ("placed tag      boyd                             right-top    12.0s\n"
                  "placed popup    PROBATION                        left-mid     80.0s\n"
                  "123.4 s, 7 segments, 20 shots, two-shots: 4\n  both        0.0s    4.0s  src 7000.0\n")


def test_plan_duration_is_found_after_the_placed_lines_and_in_the_old_format():
    rc = _run_chunks()
    assert rc.plan_duration(HOUSE_PLAN_OUT) == 123.4
    assert rc.plan_duration("600.0 s, 12 segments, 40 shots, two-shots: 9\n") == 600.0     # longform_full.py
    assert rc.plan_duration("placed banner   x   3.0 s, top\nno duration here\n") is None


def _fake_children(rc, monkeypatch, part_dir, plan_stdout=HOUSE_PLAN_OUT):
    runs, popens = [], []

    def fake_run(cmd, **kw):
        runs.append(cmd)
        if "plan" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=plan_stdout, stderr="")
        out = cmd[cmd.index("--out") + 1]
        if part_dir is not None:
            (part_dir / out).write_bytes(b"final")
        return subprocess.CompletedProcess(cmd, 0)

    class FakePopen:
        def __init__(self, cmd, stdout=None, **kw):
            popens.append(cmd)
            name = cmd[cmd.index("--out") + 1]
            stdout.write(f"video {name} 0 100 qc issues: 0\n")
            stdout.flush()
            if part_dir is not None:
                (part_dir / name).write_bytes(b"part")
            self.returncode = 0

        def poll(self):
            return 0
    monkeypatch.setattr(rc.subprocess, "run", fake_run)
    monkeypatch.setattr(rc.subprocess, "Popen", FakePopen)
    monkeypatch.setattr(rc.time, "sleep", lambda s: None)
    return runs, popens


def test_run_chunks_passes_plan_to_every_stage_and_uses_the_plan_folder(tmp_path, monkeypatch, capsys):
    rc = _run_chunks()
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    plan = str(hdir / "EDIT_PLAN.json")
    runs, popens = _fake_children(rc, monkeypatch, hdir)
    rc.main(["tools/house_longform.py", "--plan", plan, "--out", "x.mp4", "--chunks", "2"])
    stages = [c[4] for c in runs] + [c[4] for c in popens]
    assert sorted(stages) == ["finish", "plan", "video", "video"]
    for cmd in runs + popens:                                     # plan, both chunks and finish
        assert cmd[cmd.index("--plan") + 1] == plan
    assert [c[c.index("--out") + 1] for c in popens] == ["x_p00.mp4", "x_p01.mp4"]
    assert [c[c.index("--range") + 1:c.index("--range") + 3] for c in popens] == [["0.000", "61.700"],
                                                                                   ["61.700", "123.400"]]
    fin = next(c for c in runs if "finish" in c)
    assert fin[fin.index("--parts") + 1:fin.index("--parts") + 3] == ["x_p00.mp4", "x_p01.mp4"]
    assert sorted(p.name for p in (hdir / "chunk_logs").iterdir()) == ["x_p00.mp4.log", "x_p01.mp4.log"]
    assert str(hdir.resolve() / "x.mp4") in capsys.readouterr().out


def test_run_chunks_fails_a_chunk_whose_part_is_not_in_the_plan_folder(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    _fake_children(rc, monkeypatch, None)                         # the "renderer" writes no part files
    with pytest.raises(SystemExit, match="chunks still failing"):
        rc.main(["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", "x.mp4", "--chunks", "1"])


def test_run_chunks_without_plan_keeps_the_old_behaviour(tmp_path, monkeypatch):
    """Negative control: longform_full.py / longform_nurse_fast.py get no extra args, logs stay in TEMP."""
    rc = _run_chunks()
    monkeypatch.setenv("TEMP", str(tmp_path))
    runs, popens = _fake_children(rc, monkeypatch, None, "600.0 s, 12 segments, 40 shots, two-shots: 9\n")
    rc.main(["research/longform_style/longform_full.py", "--out", "full.mp4", "--chunks", "3"])
    assert runs[0][4:] == ["plan"]
    assert all("--plan" not in c for c in runs + popens) and len(popens) == 3
    assert (tmp_path / "run_chunks_logs" / "full_p00.mp4.log").is_file()


def test_run_chunks_exits_when_the_plan_stage_fails(tmp_path, monkeypatch):
    rc = _run_chunks()
    monkeypatch.setattr(rc.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout=HOUSE_PLAN_OUT, stderr="boom"))
    with pytest.raises(SystemExit, match=r"no duration \(rc 1\)"):
        rc.main(["tools/house_longform.py", "--plan", str(tmp_path / "EDIT_PLAN.json"), "--out", "x.mp4"])


# ---------------------------------------------------------------- the pipeline hook
PKG_OK = {"title": "Case title", "thumb_text": "WORDS", "dir": "x_package"}


def _hook_pipe(flag):
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    pipe.cfg = SimpleNamespace(get=lambda k, d=None: {"output.longform.house_edit": flag}.get(k, d))
    return pipe


def _review(tmp_path):
    review = tmp_path / "2026-09-28_vid_100_short_only"
    review.mkdir()
    (review / "REVIEW.txt").write_text("SHORT-ONLY REVIEW\n", encoding="utf-8")
    (review / "manifest.json").write_text(json.dumps({"workflow": "short_only"}), encoding="utf-8")
    return review


def test_hook_is_a_no_op_when_the_flag_is_off(tmp_path, monkeypatch):
    review = _review(tmp_path)
    prep = Mock()
    monkeypatch.setattr(house, "prep_and_plan", prep)
    for flag in (False, None, "manual"):                       # only a real `true` turns it on
        result = {"case_package": PKG_OK}
        _hook_pipe(flag)._house_plan(review, result)
        assert "house_longform" not in result
    prep.assert_not_called()
    assert (review / "REVIEW.txt").read_text(encoding="utf-8") == "SHORT-ONLY REVIEW\n"
    assert "house_longform" not in json.loads((review / "manifest.json").read_text(encoding="utf-8"))


def test_hook_plans_and_writes_the_review_line(tmp_path, monkeypatch):
    review = _review(tmp_path)
    prep = Mock(side_effect=lambda target, log_dir=None, timeout=None: house.house_dir(target))
    monkeypatch.setattr(house, "prep_and_plan", prep)
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)
    hdir = tmp_path.resolve() / "2026-09-28_vid_100_house"
    prep.assert_called_once_with(review, log_dir=hdir, timeout=7200.0)        # every tool bounded (2 h default)
    assert result["house_longform"]["status"] == "planned"
    last = (review / "REVIEW.txt").read_text(encoding="utf-8").splitlines()[-1]
    assert last == (f"House long-form plan ready: {hdir / 'PLAN_REVIEW.txt'} - review, then: "
                    f"boyd house {hdir} --stage render")
    assert json.loads((review / "manifest.json").read_text(encoding="utf-8"))["house_longform"]["house_dir"] == str(hdir)


@pytest.mark.parametrize("exc", [house.HouseStepError("prep", 2, ["python", "tools/house_prep.py"]),
                                 RuntimeError("boom"), SystemExit("tool called sys.exit")])
def test_hook_failure_is_recorded_and_never_raised(tmp_path, monkeypatch, exc):
    review = _review(tmp_path)
    monkeypatch.setattr(house, "prep_and_plan", Mock(side_effect=exc))
    result = {"case_package": PKG_OK, "short": {"file_path": "short.mp4"}}
    _hook_pipe(True)._house_plan(review, result)                 # must not raise
    assert result["house_longform"]["status"] == "failed" and result["short"] == {"file_path": "short.mp4"}
    assert "House long-form plan FAILED" in (review / "REVIEW.txt").read_text(encoding="utf-8")
    assert json.loads((review / "manifest.json").read_text(encoding="utf-8"))["house_longform"]["status"] == "failed"


def test_hook_records_a_plan_with_blockers_as_written_not_failed(tmp_path, monkeypatch):
    review = _review(tmp_path)
    monkeypatch.setattr(house, "prep_and_plan",
                        Mock(side_effect=house.HouseStepError("plan", 3, ["python", "tools/house_plan.py"])))
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)
    assert result["house_longform"]["status"] == "planned_with_blockers"
    last = (review / "REVIEW.txt").read_text(encoding="utf-8").splitlines()[-1]
    assert last.startswith("House long-form plan ready WITH BLOCKERS: ") and last.endswith("--stage render")


def test_hook_records_the_prep_refusal(tmp_path, monkeypatch):
    review = _review(tmp_path)
    hdir = house.house_dir(review)
    hdir.mkdir()
    (hdir / "PREP.json").write_text(json.dumps({"ok": False, "refusal": "crops: no defendant face"}), encoding="utf-8")
    monkeypatch.setattr(house, "prep_and_plan", Mock(side_effect=house.HouseStepError("prep", 2, ["x"])))
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)
    assert result["house_longform"] == {"status": "failed", "prep_refusal": "crops: no defendant face",
                                        "error": "HouseStepError: house step 'prep' failed (exit 2): x"}
    assert "(prep refused: crops: no defendant face)" in (review / "REVIEW.txt").read_text(encoding="utf-8")


def test_prep_and_plan_runs_prep_on_the_given_folder_then_plan_on_the_house_folder(tmp_path, monkeypatch):
    review = tmp_path / f"{VID}_short_only"
    review.mkdir()
    calls = []
    monkeypatch.setattr(house, "run_step",
                        lambda step, cmd, log_path=None, timeout=None: calls.append((step, cmd[-1], log_path)))
    hdir = house.prep_and_plan(review, log_dir=tmp_path / "logs")
    assert hdir == tmp_path.resolve() / f"{VID}_house"
    assert calls == [("prep", str(review.resolve()), tmp_path / "logs" / "house_prep.log"),
                     ("plan", str(hdir), tmp_path / "logs" / "house_plan.log")]


def test_hook_skips_without_a_case_package_and_survives_an_unwritable_review(tmp_path, monkeypatch):
    prep = Mock()
    monkeypatch.setattr(house, "prep_and_plan", prep)
    review = _review(tmp_path)
    result = {"case_package": {"error": "RuntimeError: claude failed"}}
    _hook_pipe(True)._house_plan(review, result)
    prep.assert_not_called()
    assert result["house_longform"]["status"] == "skipped"
    assert "not made - no case-file package (RuntimeError: claude failed)" in \
        (review / "REVIEW.txt").read_text(encoding="utf-8")
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(tmp_path / "missing" / "2026-09-28_vid_1", result)   # no folder: still no raise
    assert result["house_longform"]["status"] in ("planned", "failed")


def test_produce_keeps_the_short_when_the_house_plan_fails(tmp_path, monkeypatch):
    """End to end through produce() with the real config (house_edit: true): prep blows up, the Short stands."""
    from test_short_first import CASE, DOCKET, LONG, _longform_ok, _pipe
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    assert pipe.cfg.get("output.longform.house_edit") is True
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))

    def fake_case_package(review_dir, *a):
        a[4]["case_package"] = dict(PKG_OK, dir=str(Path(review_dir).parent / "pkg"))
    pipe._case_package = fake_case_package
    monkeypatch.setattr(house, "prep_and_plan", Mock(side_effect=house.HouseStepError("prep", 1, ["x"])))
    result = pipe.produce(DOCKET, CASE)
    assert order == ["short", "longform", "thumbnail"]
    assert result["short"]["duration_s"] == 40.0 and result["longform"]["duration_s"] == 600.0
    assert result["house_longform"]["status"] == "failed"


def test_produce_with_the_flag_off_never_touches_the_house_tools(tmp_path, monkeypatch):
    from test_short_first import CASE, DOCKET, LONG, _longform_ok, _pipe
    pipe, order = _pipe(tmp_path, monkeypatch, LONG)
    pipe.cfg._data["output"]["longform"]["house_edit"] = False
    monkeypatch.setattr(longform, "build_longform", _longform_ok(order))

    def fake_case_package(review_dir, *a):
        a[4]["case_package"] = dict(PKG_OK, dir=str(Path(review_dir).parent / "pkg"))
    pipe._case_package = fake_case_package
    prep = Mock()
    monkeypatch.setattr(house, "prep_and_plan", prep)
    result = pipe.produce(DOCKET, CASE)
    prep.assert_not_called()
    assert "house_longform" not in result and result["short"]["duration_s"] == 40.0


# ---------------------------------------------------------------- review 2026-09-30: render gates and reviewed plans
def test_render_stops_at_the_check_when_blockers_remain(tmp_path, monkeypatch, capsys):
    """The render re-checks the (hand-edited) plan first; blockers stop it before anything is rendered or spent."""
    _, hdir = _case_dirs(tmp_path)
    calls = _steps(monkeypatch, fail="check", rc=3)
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 3
    assert [c[0] for c in calls] == ["check"]
    assert "BLOCKERS remain" in capsys.readouterr().out


def test_render_needs_approval_before_the_narration_is_generated(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    _steps(monkeypatch, fail="intro", rc=4)                        # house_intro exits 4: narration needs generating
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 4
    assert "--approve-voice" in capsys.readouterr().out
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(hdir), "--stage", "render", "--approve-voice"]) == 0
    assert calls[3][0] == "intro" and calls[3][1][-1] == "--approve-voice"


def test_a_reviewed_plan_is_never_replanned_without_replan(tmp_path, monkeypatch, capsys):
    review, hdir = _case_dirs(tmp_path)
    (hdir / "EDIT_PLAN.json").write_text(json.dumps({"edit": [1, 2], "review": {"by": "Nathan"}}), encoding="utf-8")
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(review), "--stage", "all"]) == house.PLAN_KEPT_RC
    assert calls == [] and "NOT re-planned" in capsys.readouterr().out
    assert cli.main(["house", str(review), "--stage", "plan", "--replan"]) == 0
    assert calls[-1][0] == "plan" and calls[-1][1][-1] == "--replan"


def test_plan_reviewed_uses_the_planner_stamp():
    plan = {"edit": [1.0, 2.0], "overlays": []}
    plan["plan_check"] = {"planner_sha256": house.plan_fingerprint(plan)}
    assert house.plan_reviewed(plan) is None                          # the planner's own, untouched
    assert house.plan_reviewed(json.loads(json.dumps(plan))) is None  # survives the JSON round trip
    edited = dict(plan, edit=[1.5, 2.0])
    assert "edited" in house.plan_reviewed(edited)
    assert house.plan_reviewed(dict(plan, review={"by": "x"})) == "marked reviewed"
    assert "not stamped" in house.plan_reviewed({"edit": [1, 2]})   # hand-made / older planner: protected
    assert house.plan_reviewed({}) is None


def test_hook_keeps_a_reviewed_plan_and_never_runs_prep(tmp_path, monkeypatch):
    review = _review(tmp_path)
    hdir = house.house_dir(review)
    hdir.mkdir()
    (hdir / "EDIT_PLAN.json").write_text(json.dumps({"edit": [1, 2], "review": {"by": "x"}}), encoding="utf-8")
    prep = Mock()
    monkeypatch.setattr(house, "prep_and_plan", prep)
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)
    prep.assert_not_called()
    assert result["house_longform"]["status"] == "kept_reviewed"
    assert "not re-planned" in (review / "REVIEW.txt").read_text(encoding="utf-8")


def test_hook_records_house_plans_own_refusal_as_kept(tmp_path, monkeypatch):
    review = _review(tmp_path)
    monkeypatch.setattr(house, "prep_and_plan", Mock(side_effect=house.HouseStepError("plan", 4, ["x"])))
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)
    assert result["house_longform"]["status"] == "kept_reviewed"


def test_hook_survives_a_broken_house_module(tmp_path, monkeypatch):
    """`from . import house` sits inside the hook's try: an ImportError is recorded, never raised into the Short."""
    import sys

    import boydclips
    review = _review(tmp_path)
    monkeypatch.setitem(sys.modules, "boydclips.house", None)
    monkeypatch.delattr(boydclips, "house")
    result = {"case_package": PKG_OK}
    _hook_pipe(True)._house_plan(review, result)                      # must not raise
    assert result["house_longform"]["status"] == "failed"
    assert result["house_longform"]["error"].startswith("ModuleNotFoundError")        # an ImportError subclass


def test_run_step_times_out_and_names_the_step(monkeypatch):
    def fake_run(cmd, **kw):
        assert kw["timeout"] == 5.0
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    monkeypatch.setattr(house, "run_process", fake_run)
    with pytest.raises(house.HouseStepError, match=r"'prep' failed \(timed out after 5 s\)") as ei:
        house.run_step("prep", ["python", "x.py"], timeout=5.0)
    assert ei.value.returncode == house.STEP_TIMEOUT_RC


def _house_inputs(hdir):
    (hdir / "EDIT_PLAN.json").write_text(json.dumps({"edit": [1, 2]}), encoding="utf-8")
    for name in ("words_large.json", "track.npz", "PREP.json", "vo_intro.mp3"):
        (hdir / name).write_bytes(name.encode())


def test_render_in_a_work_folder_syncs_inputs_and_points_back(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    _house_inputs(hdir)
    work = tmp_path / "work"
    calls = _steps(monkeypatch)
    assert cli.main(["house", str(hdir), "--stage", "render", "--workdir", str(work)]) == 0
    wdir = work.resolve() / hdir.name
    assert calls[0][1][-2:] == [str(hdir.resolve()), "--check"]                   # the plan is checked where it lives
    for step, cmd in calls[1:]:
        if step == "watch":                                                        # watches the work folder's file
            assert cmd[-1] == str(wdir / "house_longform.mp4")
            continue
        assert cmd[cmd.index("--plan") + 1] == str(wdir / "EDIT_PLAN.json")        # everything else renders there
    for name in ("EDIT_PLAN.json", "words_large.json", "track.npz", "PREP.json", "vo_intro.mp3"):
        assert (wdir / name).read_bytes() == (hdir / name).read_bytes()
    rec = json.loads((hdir / "RENDER.json").read_text(encoding="utf-8"))
    assert rec["final"] == str(wdir / "house_longform.mp4")
    assert str(wdir / "house_longform.mp4") in capsys.readouterr().out


def test_work_folder_sync_never_overwrites_a_newer_edit_there(tmp_path):
    import os
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    _house_inputs(hdir)
    wdir = house.sync_workdir(hdir, tmp_path / "work")
    (wdir / "EDIT_PLAN.json").write_text('{"edit": [9, 9]}', encoding="utf-8")
    later = (hdir / "EDIT_PLAN.json").stat().st_mtime + 60
    os.utime(wdir / "EDIT_PLAN.json", (later, later))
    with pytest.raises(RuntimeError, match="differs .* and is newer"):
        house.sync_workdir(hdir, tmp_path / "work")
    (hdir / "EDIT_PLAN.json").write_text('{"edit": [3, 4]}', encoding="utf-8")   # an older work copy is replaced
    os.utime(wdir / "EDIT_PLAN.json", (0, 0))
    house.sync_workdir(hdir, tmp_path / "work")
    assert (wdir / "EDIT_PLAN.json").read_text(encoding="utf-8") == '{"edit": [3, 4]}'


def test_run_chunks_fails_a_chunk_whose_log_reports_a_corrupt_jpeg(tmp_path, monkeypatch):
    """libjpeg only warns on a truncated tile and the chunk exits 0 with a grey frame in it (jumpsuit, 6:08)."""
    rc = _run_chunks()
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    runs, popens = _fake_children(rc, monkeypatch, hdir)
    good_popen = rc.subprocess.Popen

    class BadPopen(good_popen):
        def __init__(self, cmd, stdout=None, **kw):
            stdout.write("Premature end of JPEG file\n")
            super().__init__(cmd, stdout=stdout, **kw)
    monkeypatch.setattr(rc.subprocess, "Popen", BadPopen)
    with pytest.raises(SystemExit, match="chunks still failing"):
        rc.main(["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", "x.mp4", "--chunks", "1"])
    assert len(popens) == 1  # A corrupt input cannot improve by rendering it twice more.
    assert not any("finish" in cmd for cmd in runs)


def test_run_chunks_still_retries_transient_failures_but_not_corrupt_inputs(tmp_path, monkeypatch):
    rc = _run_chunks()
    hdir = tmp_path / "house"
    hdir.mkdir()
    runs, _ = _fake_children(rc, monkeypatch, hdir)
    attempted = []

    def parts(script, jobs, parallel, logdir, extra, part_dir):
        attempted.append([job[0] for job in jobs])
        failed = []
        for job in jobs:
            text = "Premature end of JPEG file" if job[0] == 0 else "MemoryError"
            (logdir / f"{job[3]}.log").write_text(text)
            if len(attempted) == 1 or job[0] == 0:
                failed.append(job)
        return failed

    monkeypatch.setattr(rc, "run_parts", parts)
    with pytest.raises(SystemExit, match="chunks still failing"):
        rc.main(["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", "x.mp4", "--chunks", "2"])
    assert attempted == [[0, 1], [1]]
    assert not any("finish" in cmd for cmd in runs)


def test_run_chunks_preflight_checks_the_disk_and_renders_nothing(tmp_path, monkeypatch, capsys):
    rc = _run_chunks()
    hdir = tmp_path / f"{VID}_house"
    hdir.mkdir()
    runs, popens = _fake_children(rc, monkeypatch, hdir)
    rc.main(["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", "x.mp4", "--preflight"])
    assert [c[4] for c in runs] == ["plan"] and popens == []
    assert "preflight ok: 123.4 s body" in capsys.readouterr().out
    monkeypatch.setattr(rc.shutil, "disk_usage", lambda p: SimpleNamespace(free=2e9))
    with pytest.raises(SystemExit, match="not enough disk"):
        rc.main(["tools/house_longform.py", "--plan", str(hdir / "EDIT_PLAN.json"), "--out", "x.mp4", "--preflight"])


def test_disk_need_counts_the_parts_once_for_the_house_renderer():
    rc = _run_chunks()
    house_need = rc.disk_need_gb(562.4, "tools/house_longform.py")
    assert 20.5 < house_need < 21.5                      # 9.1 GB parts + 3 x 3.6 GB encodes + 1 GB (was ~30 GB)
    assert rc.disk_need_gb(562.4, "research/longform_style/longform_full.py") > house_need + 9


# ---------------------------------------------------------------- the watch-back loop (2026-10-03)
def _watch_steps(monkeypatch, watch_rcs, fail=None):
    """run_step fake: chunks writes the file (with a marker of which render made it); each watch call raises the
    next return code from watch_rcs (0 = ship)."""
    calls, renders = [], [0]
    rcs = list(watch_rcs)

    def run_step(step, cmd, log_path=None):
        calls.append((step, cmd))
        if step == fail:
            raise house.HouseStepError(step, 3, cmd)
        if step == "chunks":
            renders[0] += 1
            plan = Path(cmd[cmd.index("--plan") + 1])
            (plan.parent / cmd[cmd.index("--out") + 1]).write_bytes(f"render {renders[0]}".encode())
        if step == "watch":
            (Path(cmd[2]) / house.WATCH_NAME).mkdir(exist_ok=True)
            (Path(cmd[2]) / house.WATCH_NAME / "WATCH.json").write_text("{}", encoding="utf-8")
            rc = rcs.pop(0)
            if rc:
                raise house.HouseStepError(step, rc, cmd)
    monkeypatch.setattr(house, "run_step", run_step)
    monkeypatch.setattr(house, "media_stats", lambda p: {"duration_s": 1.0, "integrated_lufs": -14.0,
                                                         "lra_lu": 6.0, "true_peak_dbtp": -1.6})
    return calls


RENDER = ["check", "tilecache", "preflight", "intro", "layers", "chunks"]


def test_a_revise_verdict_revises_the_plan_once_renders_again_and_keeps_the_first_cut(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC, 0])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 0
    assert [c[0] for c in calls] == RENDER + ["watch", "revise"] + RENDER + ["watch"]
    rev = dict(calls)["revise"]
    assert rev[1:] == [str(ROOT / "tools" / "house_plan.py"), str(hdir.resolve()), "--revise",
                       str(hdir.resolve() / "_watch" / "WATCH.json")]
    assert (hdir / "house_longform_v1.mp4").read_bytes() == b"render 1"          # the first cut is kept
    assert (hdir / "house_longform.mp4").read_bytes() == b"render 2"             # the revision is the final
    assert (hdir / "_watch_v1" / "WATCH.json").is_file()
    assert "Revised cut watched: SHIP" in capsys.readouterr().out


def test_the_loop_runs_once_even_when_the_revised_cut_still_has_notes(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC, house.WATCH_REVISE_RC])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 0
    assert [c[0] for c in calls].count("revise") == 1 and [c[0] for c in calls].count("chunks") == 2
    assert "still has notes" in capsys.readouterr().out


def test_no_watch_skips_the_watch_back_and_no_revise_only_reports(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [])
    assert cli.main(["house", str(hdir), "--stage", "render", "--no-watch"]) == 0
    assert [c[0] for c in calls] == RENDER
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC])
    assert cli.main(["house", str(hdir), "--stage", "render", "--no-revise"]) == 0
    assert [c[0] for c in calls] == RENDER + ["watch"]
    assert "--no-revise: not re-made" in capsys.readouterr().out


def test_a_watch_back_that_cannot_run_fails_the_render_loudly(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    _watch_steps(monkeypatch, [2])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 1
    assert "did NOT run" in capsys.readouterr().out


def test_intentional_unreviewed_render_returns_pending_without_revision(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_NOT_REVIEWED_RC])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == house.WATCH_NOT_REVIEWED_RC
    assert [c[0] for c in calls] == RENDER + ["watch"]
    assert "Candidate rendered; editorial review remains pending" in capsys.readouterr().out
    assert not (hdir / "house_longform_v1.mp4").exists()


def test_intentional_unreviewed_watch_stage_is_not_a_crash(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_NOT_REVIEWED_RC])
    assert cli.main(["house", str(hdir), "--stage", "watch"]) == house.WATCH_NOT_REVIEWED_RC
    assert [c[0] for c in calls] == ["watch"]
    assert "Candidate exists; editorial review remains pending" in capsys.readouterr().out


def test_a_revision_with_blockers_stops_and_leaves_the_first_cut_as_the_final(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC], fail="revise")
    assert cli.main(["house", str(hdir), "--stage", "render"]) == house.PLAN_BLOCKERS_RC
    assert [c[0] for c in calls] == RENDER + ["watch", "revise"]
    assert (hdir / "house_longform.mp4").read_bytes() == b"render 1"            # still there: copied, not moved


def test_watch_stage_runs_the_watch_back_alone(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC])
    assert cli.main(["house", str(hdir), "--stage", "watch"]) == house.WATCH_REVISE_RC
    assert [c[0] for c in calls] == ["watch"]
    assert calls[0][1][2:] == [str(hdir.resolve()), "--video", str(hdir.resolve() / "house_longform.mp4")]


def test_watch_stage_watches_the_work_folder_file_render_json_points_at(tmp_path, monkeypatch):
    _, hdir = _case_dirs(tmp_path)
    work = tmp_path / "w" / "house_longform.mp4"
    (hdir / "RENDER.json").write_text(json.dumps({"final": str(work)}), encoding="utf-8")
    calls = _watch_steps(monkeypatch, [0])
    assert cli.main(["house", str(hdir), "--stage", "watch"]) == 0
    assert calls[0][1][-1] == str(work.resolve())


def test_a_second_render_of_a_revised_plan_never_revises_again(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    (hdir / "EDIT_PLAN.json").write_text(json.dumps({"watch_revision": {"verdict": "revise"}}), encoding="utf-8")
    monkeypatch.setattr(house, "reviewed_plan", lambda h: None)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 0
    assert [c[0] for c in calls] == RENDER + ["watch"]
    assert "already its one watch-back revision" in capsys.readouterr().out


def test_the_revised_render_never_reuses_the_voice_approval(tmp_path, monkeypatch):
    _, hdir = _case_dirs(tmp_path)
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC, 0])
    assert cli.main(["house", str(hdir), "--stage", "render", "--approve-voice"]) == 0
    intros = [c[1] for c in calls if c[0] == "intro"]
    assert "--approve-voice" in intros[0] and "--approve-voice" not in intros[1]


def test_a_plan_a_person_reviewed_is_never_revised_automatically(tmp_path, monkeypatch, capsys):
    _, hdir = _case_dirs(tmp_path)
    (hdir / "EDIT_PLAN.json").write_text(json.dumps({"edit": [1, 2], "review": "Nathan"}), encoding="utf-8")
    calls = _watch_steps(monkeypatch, [house.WATCH_REVISE_RC])
    assert cli.main(["house", str(hdir), "--stage", "render"]) == 0
    assert [c[0] for c in calls] == RENDER + ["watch"]
    assert "NOT applied automatically" in capsys.readouterr().out
