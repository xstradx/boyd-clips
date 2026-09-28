import copy
import json
from unittest.mock import Mock

from boydclips import render
from boydclips.config import load_config


def test_short_encode_uses_capped_crf_and_keeps_faststart(tmp_path, monkeypatch):
    cfg = copy.deepcopy(load_config().require("output.short"))
    cfg.update(watermark=None, vertical_mode="duo_fill")
    commands = []
    monkeypatch.setattr(render, "_run", lambda args, **kw: commands.append(args))
    monkeypatch.setattr(render, "probe_duration", lambda path: 30.0)
    render.render_short(tmp_path / "source.mp4", 0, [render.Segment(0, 30)], cfg,
                        None, tmp_path / "short.mp4",
                        tile_crops=("crop=400:356:0:0", "crop=400:356:400:0"))
    command = commands[-1]
    for key, value in [("-crf", "22"), ("-preset", "veryfast"), ("-maxrate", "8M"),
                       ("-bufsize", "16M"), ("-movflags", "+faststart")]:
        assert command[command.index(key) + 1] == value
    assert "-b:v" not in command and "-minrate" not in command
    assert cfg["resolution"] == [1080, 1920] and cfg["fps"] == 30


def test_average_bitrate_rollback_and_longform_encode_still_work():
    args = render.encode_args({"encode": {"mode": "average_bitrate", "preset": "slow",
        "video_bitrate": "12M", "minrate": "12M", "maxrate": "12M", "bufsize": "24M",
        "x264_params": "nal-hrd=cbr:force-cfr=1"}})
    assert args[args.index("-b:v") + 1] == "12M"
    assert args[args.index("-minrate") + 1] == "12M"
    assert args[args.index("-maxrate") + 1] == "12M"
    args = render.encode_args(load_config().require("output.longform"))
    assert args[args.index("-crf") + 1] == "16"
    assert args[args.index("-preset") + 1] == "slow"
    assert "-maxrate" not in args


def test_bare_run_never_opens_pipeline_and_one_case_command_is_unchanged(monkeypatch):
    from boydclips import cli
    factory = Mock()
    monkeypatch.setattr(cli, "Pipeline", factory)
    assert cli.main(["run"]) == 2
    factory.assert_not_called()
    monkeypatch.setattr(cli, "setup_logging", lambda *a: None)
    pipe = factory.return_value
    pipe.run_case.return_value = None
    assert cli.main(["run", "--case", "synthetic:100"]) == 0
    pipe.run_case.assert_called_once_with("synthetic:100", dry_run=False, revisit_reason=None, workflow="full_pair")
    pipe.run_daily.assert_not_called()


def test_daily_requires_flag_but_stored_bank_dry_run_still_works(monkeypatch):
    from boydclips import cli
    factory = Mock()
    factory.return_value.run_daily.return_value = []
    monkeypatch.setattr(cli, "Pipeline", factory)
    monkeypatch.setattr(cli, "setup_logging", lambda *a: None)
    assert cli.main(["run", "--daily"]) == 0
    factory.return_value.run_daily.assert_called_once_with(limit=None, dry_run=False)
    factory.reset_mock()
    assert cli.main(["run", "--dry-run"]) == 0
    factory.return_value.run_daily.assert_called_once_with(limit=None, dry_run=True)


def test_review_quote_snaps_to_source_or_stays_unknown():
    from boydclips.payoff_editor import packaging_evidence
    from boydclips.transcribe import Word
    words = [Word(100 + i * .3, w) for i, w in enumerate(
        "Why did you never report? I sentence you to eight months in state jail.".split())]
    case = {"start_s": 100, "end_s": 115, "hook_start_s": 100}
    exact = packaging_evidence({**case, "hook_quote": "Why did you never report?"}, words)
    assert exact["quote_status"] == "exact" and exact["hook_verified"]
    snapped = packaging_evidence({**case, "hook_quote": "Why didn't you ever report?"}, words)
    assert snapped["quote_status"] == "snapped_to_transcript"
    assert snapped["hook_line"] == "Why did you never report?"
    unknown = packaging_evidence({**case, "hook_quote": "The moon is made of cheese."}, words)
    assert unknown["quote_status"] == "unknown"
    assert unknown["hook_line"] == "UNKNOWN" and not unknown["hook_verified"]
    assert "eight months" in unknown["summary"]
    # the finder's 4-8 word start quote sits inside a longer caption line
    # (bHAuH5U4NYI:8338 "so why are you using drugs on" was held as unverified)
    inside = packaging_evidence({**case, "hook_quote": "you to eight months in"}, words)
    assert inside["quote_status"] == "exact" and inside["hook_verified"]


def test_copy_reuse_preserves_pairs_by_label_and_keeps_current_overrides(tmp_path):
    from boydclips.pipeline import Pipeline
    pipe = Pipeline.__new__(Pipeline)
    pairs = [{"label": label, "title": f"Title {label}", "thumbnail_text": f"Text {label}"}
             for label in "CAB"]
    (tmp_path / "manifest.json").write_text(json.dumps({"source": {"video_id": "synthetic"},
        "case": {"start_s": 100}, "packaging": {"packaging_pairs": pairs}}))
    pkg = {}
    override = {"label": "B", "title": "Locked B title", "thumbnail_text": "LOCKED B TEXT"}
    pipe._payoff_packaging_copy(pkg, {"packaging_pairs": [override]}, "synthetic:100", tmp_path, None)
    assert pkg["packaging_pairs"] == [pairs[1], override, pairs[0]]
    assert pkg["longform_title"] == "Title A" and pkg["thumbnail_quote"] == "Text A"
    assert pkg["short_title"] == "Title C"
    assert "producer_brain" not in pkg


def test_copy_cannot_leak_from_other_case_or_mix_incomplete_pair(tmp_path):
    from boydclips.pipeline import Pipeline
    pipe = Pipeline.__new__(Pipeline)
    other = {"case_source": {"internal_case_id": "other:100", "video_id": "other"},
             "title_angles": [{"title": f"Title {label}"} for label in "ABC"],
             "thumbnail_plan": [{"concept": label, "text": f"Text {label}"} for label in "ABC"]}
    (tmp_path / "producer_plan.json").write_text(json.dumps(other))
    pkg = {}
    pipe._payoff_packaging_copy(pkg, {}, "synthetic:100", tmp_path, other)
    assert all(row["title"] == row["thumbnail_text"] == "UNKNOWN" for row in pkg["packaging_pairs"])
    matching = copy.deepcopy(other)
    matching["case_source"] = {"internal_case_id": "synthetic:100", "video_id": "synthetic"}
    matching["thumbnail_plan"].reverse()
    pipe._payoff_packaging_copy(pkg, {"packaging_pairs": [{"label": "A", "title": "New A"}]},
                               "synthetic:100", tmp_path, matching)
    assert pkg["packaging_pairs"][0]["title"] == pkg["packaging_pairs"][0]["thumbnail_text"] == "UNKNOWN"
    assert pkg["packaging_pairs"][1]["title"] == "Title B"
    assert pkg["packaging_pairs"][1]["thumbnail_text"] == "Text B"


def test_malformed_copy_sidecar_and_unlabelled_rows_do_not_abort(tmp_path):
    from boydclips.pipeline import Pipeline
    (tmp_path / "manifest.json").write_text('{"source": []}')
    (tmp_path / "producer_plan.json").write_text('{"case_source": "broken"}')
    pkg = {}
    Pipeline.__new__(Pipeline)._payoff_packaging_copy(
        pkg, {"packaging_pairs": [{"title": "Unlabelled"}]}, "synthetic:100", tmp_path, None)
    assert all(row["title"] == "UNKNOWN" for row in pkg["packaging_pairs"])
