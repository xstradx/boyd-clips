import copy
from unittest.mock import Mock

from boydclips import render
from boydclips.config import load_config


def test_short_render_is_a_near_lossless_intermediate_and_keeps_faststart(tmp_path, monkeypatch):
    cfg = copy.deepcopy(load_config().require("output.short"))
    cfg.update(watermark=None, vertical_mode="duo_fill")
    commands = []
    monkeypatch.setattr(render, "_run", lambda args, **kw: commands.append(args))
    monkeypatch.setattr(render, "probe_duration", lambda path: 30.0)
    render.render_short(tmp_path / "source.mp4", 0, [render.Segment(0, 30)], cfg,
                        None, tmp_path / "short.mp4",
                        tile_crops=("crop=400:356:0:0", "crop=400:356:400:0"))
    command = commands[-1]
    for key, value in [("-crf", "10"), ("-preset", "veryfast"), ("-movflags", "+faststart"),
                       ("-b:a", "384k")]:
        assert command[command.index(key) + 1] == value
    assert "-b:v" not in command and "-minrate" not in command and "-maxrate" not in command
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


def test_delivery_encode_is_slow_high_profile_closed_gop_bt709():
    sh = load_config().require("output.short")
    d = render.short_delivery(sh)
    assert d and (d["width"], d["height"]) == (1440, 2560)
    args = render.delivery_encode_args({**d, "encoder": "x264"}, sh["fps"], "x264")
    pairs = {args[i]: args[i + 1] for i in range(len(args) - 1)}
    assert pairs["-preset"] == "slow" and pairs["-profile:v"] == "high" and pairs["-crf"] == "11"
    assert pairs["-maxrate"] == "28M" and pairs["-bufsize"] == "56M"
    assert pairs["-g"] == "60" and pairs["-keyint_min"] == "30" and pairs["-bf"] == "2"
    assert pairs["-flags"] == "+cgop" and pairs["-pix_fmt"] == "yuv420p"
    for key in ("-color_primaries", "-color_trc", "-colorspace"):
        assert pairs[key] == "bt709"
    assert render.short_delivery({**sh, "delivery": {"enabled": False}}) is None
    assert render.short_delivery({k: v for k, v in sh.items() if k != "delivery"}) is None


def test_deliver_short_is_one_encode_with_speed_and_lanczos_upscale(tmp_path, monkeypatch):
    sh = copy.deepcopy(load_config().require("output.short"))
    commands = []
    monkeypatch.setattr(render, "_run", lambda args, **kw: commands.append(args))
    monkeypatch.setenv("BOYD_ENCODER", "x264")
    rec = render.deliver_short(tmp_path / "short_1x.mp4", tmp_path / "short.mp4", 1.15, sh)
    assert len(commands) == 1
    cmd = commands[0]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "setpts=PTS/1.1500" in graph and "atempo=1.1500" in graph
    assert "scale=1440:2560:flags=lanczos" in graph
    assert graph.index("setpts") < graph.index("scale=")
    assert cmd[cmd.index("-b:a") + 1] == "384k" and cmd[cmd.index("-ar") + 1] == "48000"
    assert cmd[cmd.index("-movflags") + 1] == "+faststart"
    assert cmd.count("libx264") == 1
    assert rec["width"] == 1440 and rec["height"] == 2560 and rec["gop_frames"] == 60
    # at 1x and at the render's own size: no retime, no scale, same encode
    commands.clear()
    render.deliver_short(tmp_path / "a.mp4", tmp_path / "b.mp4", 1.0,
                         {**sh, "delivery": {**sh["delivery"], "width": 1080, "height": 1920}})
    graph = commands[0][commands[0].index("-filter_complex") + 1]
    assert "setpts" not in graph and "atempo" not in graph and "scale=" not in graph


def test_bare_run_never_opens_pipeline_and_one_case_command_is_unchanged(monkeypatch):
    from boydclips import cli
    factory = Mock()
    monkeypatch.setattr(cli, "Pipeline", factory)
    assert cli.main(["run"]) == 2
    factory.assert_not_called()
    monkeypatch.setattr(cli, "setup_logging", lambda *a: None)
    pipe = factory.return_value
    pipe.run_case.return_value = None
    assert cli.main(["run", "--case", "synthetic:100"]) == 1  # requested case produced no artifact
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




def test_nvenc_is_the_default_delivery_encoder_with_matching_caps(monkeypatch):
    monkeypatch.delenv("BOYD_ENCODER", raising=False)
    monkeypatch.setattr(render, "nvenc_available", lambda refresh=False: True)
    sh = load_config().require("output.short")
    d = render.short_delivery(sh)
    assert render.resolve_encoder(d) == "nvenc"
    args = render.delivery_encode_args(d, sh["fps"])
    pairs = {args[i]: args[i + 1] for i in range(len(args) - 1)}
    assert pairs["-c:v"] == "h264_nvenc" and pairs["-preset"] == "p4" and pairs["-tune"] == "hq"
    assert pairs["-rc"] == "vbr" and pairs["-cq"] == "18" and pairs["-b:v"] == "0"
    assert pairs["-maxrate"] == "28M" and pairs["-bufsize"] == "56M" and pairs["-g"] == "60"
    assert pairs["-spatial-aq"] == "1" and pairs["-temporal-aq"] == "1" and pairs["-pix_fmt"] == "yuv420p"
    assert pairs["-colorspace"] == "bt709" and pairs["-color_range"] == "tv"
    assert "libx264" not in args and "-crf" not in args
    # the long-form block takes the same path with its own cap
    lf = render.delivery_encode_args(load_config().require("output.longform.delivery"), 30)
    assert "h264_nvenc" in lf and lf[lf.index("-maxrate") + 1] == "24M"


def test_config_and_env_choose_x264_and_missing_nvenc_falls_back(monkeypatch):
    monkeypatch.delenv("BOYD_ENCODER", raising=False)
    monkeypatch.setattr(render, "nvenc_available", lambda refresh=False: True)
    assert render.resolve_encoder({"encoder": "x264"}) == "x264"
    monkeypatch.setenv("BOYD_ENCODER", "x264")
    assert render.resolve_encoder({"encoder": "nvenc"}) == "x264"
    monkeypatch.delenv("BOYD_ENCODER")
    monkeypatch.setattr(render, "nvenc_available", lambda refresh=False: False)
    assert render.resolve_encoder({"encoder": "nvenc"}) == "x264"
    args = render.delivery_encode_args({"encoder": "nvenc"}, 30)
    assert "libx264" in args and "-crf" in args


def test_nvenc_run_failure_retries_once_on_libx264(tmp_path, monkeypatch):
    monkeypatch.delenv("BOYD_ENCODER", raising=False)
    monkeypatch.setattr(render, "nvenc_available", lambda refresh=False: True)
    sh = copy.deepcopy(load_config().require("output.short"))
    commands = []

    def fake_run(args, **kw):
        commands.append(args)
        if "h264_nvenc" in args:
            raise RuntimeError("command failed: ffmpeg\nOpenEncodeSessionEx failed")

    monkeypatch.setattr(render, "_run", fake_run)
    rec = render.deliver_short(tmp_path / "a.mp4", tmp_path / "b.mp4", 1.1, sh)
    assert len(commands) == 2 and "h264_nvenc" in commands[0] and "libx264" in commands[1]
    assert rec["encoder"] == "x264" and rec["preset"] == "slow" and rec["crf"] == 11
    # an x264 failure is not retried
    commands.clear()
    monkeypatch.setenv("BOYD_ENCODER", "x264")
    monkeypatch.setattr(render, "_run", lambda args, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    import pytest
    with pytest.raises(RuntimeError):
        render.deliver_short(tmp_path / "a.mp4", tmp_path / "b.mp4", 1.1, sh)
