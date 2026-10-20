"""Regression controls for the observed October 6 local rendering holds."""
import copy
from pathlib import Path
import json
import subprocess

import pytest
from boydclips import captions, render, payoff_editor as editor, short_validator
from boydclips.config import load_config


def test_large_windows_filter_preserves_the_exact_graph(tmp_path, monkeypatch):
    monkeypatch.setattr(render.os, 'name', 'nt')
    graph = '[0:v]null' + ',null' * 7000 + '[out]'
    command = ['ffmpeg', '-filter_complex', graph, '-map', '[out]', 'out.mp4']
    result = render._filter_script_command(command, tmp_path)
    assert result[1] == '-filter_complex_script'
    assert Path(result[2]).read_text(encoding='utf-8') == graph
    assert result[3:] == command[3:]


def test_small_filter_stays_inline(tmp_path):
    command = ['ffmpeg', '-filter_complex', '[0:v]null[out]', 'out.mp4']
    assert render._filter_script_command(command, tmp_path) == command
    assert not list(tmp_path.iterdir())


def test_standalone_acknowledgement_does_not_require_a_missing_caption():
    def line(text):
        return editor._Line([editor._Token(i, float(i), i + .2, word)
                             for i, word in enumerate(text.split())], 0)
    assert editor._ends_sentence(line('all right'))
    assert editor._ends_sentence(line('alright'))
    assert not editor._ends_sentence(line('all right because'))
    assert not editor._ends_sentence(line('because the court'))
    assert not editor._ends_sentence(line('no'))


@pytest.mark.parametrize('damage', [None, 'wrong', 'missing', 'unknown', 'silent'])
def test_brand_card_requires_configured_text_visible_and_audible(damage):
    ev = json.loads((Path(__file__).parent/'fixtures/short_validator_evidence.json').read_text())
    ev['end_card'].update(text='TEXAS TRIAL TRACKER', expected_text='TEXAS TRIAL TRACKER')
    if damage == 'wrong':
        ev['end_card']['text'] = 'FULL VIDEO OUT NOW'
    elif damage == 'missing':
        ev['end_card']['text_present'] = False
    elif damage == 'unknown':
        ev['end_card'].update(text='UNKNOWN', expected_text='UNKNOWN')
    elif damage == 'silent':
        ev['end_card']['whoosh_audible'] = False
    assert bool(short_validator.problems(ev)) == (damage is not None)


def test_real_ffmpeg_reads_a_long_filter_script(tmp_path):
    # A long, valid graph demonstrates the file route beyond a mocked argv.
    graph = '[0:v]null' + ',null' * 6500 + '[out]'
    out = tmp_path/'smoke.mp4'
    render._run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                 'color=s=16x16:d=0.1:r=10', '-filter_complex', graph,
                 '-map', '[out]', '-frames:v', '1', str(out)], timeout=60)
    assert out.stat().st_size > 0


def _live_rail_style():
    cfg = copy.deepcopy(load_config().require("output.short.captions"))
    cfg.update(cfg.pop("rail"))
    return captions.resolve_style(cfg)


def _burn_navy(tmp_path, ass, with_captions):
    """A real 1080x1920 clip, captions burned by the same libass path the render
    uses (or deliberately not burned, for the control)."""
    import os
    fonts = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    out = tmp_path / ("capped.mp4" if with_captions else "uncapped.mp4")
    command = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
               "-i", "color=c=navy:s=1080x1920:r=30:d=10"]
    if with_captions:
        rel = os.path.relpath(fonts, ass.parent).replace("\\", "/")
        command += ["-vf", f"ass={ass.name}:fontsdir='{rel}'", "-fps_mode", "passthrough"]
    command += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(command, check=True, cwd=ass.parent)
    return out


def test_short_glide_card_is_sampled_where_the_caption_is_drawn(tmp_path):
    """DvhWK_BfG6A:11900 (2026-10-06): a 0.36 s glide card ("HE SAYS", spoken
    7.89, cleared 8.25, reveal lag 0.04) was sampled inside its own fade, so the
    caption layer had no ink and the side check reported a caption that WAS on
    the file as missing. The sample instant has to land after the last word's
    slide and before the exit, or the check cannot see what it is checking.

    Positive control: the caption really burned, so it is found where it is.
    Negative control: the same clip with the caption never burned must fail.
    """
    style = _live_rail_style()
    assert style.get("motion") == "glide"          # the bug is glide-specific
    card = {"tokens": ["HE", "SAYS"], "words": [[7.89, "HE"], [7.96, "SAYS"]],
            "start_s": 7.89, "clear_s": 8.25, "x_left": 100, "side": "center"}
    ass = tmp_path / "rail.ass"
    render.build_rail_ass([card], style, 10.0, ass)

    good = render.caption_side_frames(_burn_navy(tmp_path, ass, True), ass, [card], style)
    assert good["ok"], good["detail"]
    assert len(good["rows"]) == 1                  # sampled, not skipped for an empty mask
    assert good["rows"][0]["present_frac"] >= 0.6  # the drawn caption is in the file

    control = render.caption_side_frames(_burn_navy(tmp_path, ass, False), ass, [card], style)
    assert not control["ok"], "an uncaptioned clip must never pass the caption-side check"
    assert not any(r["present_frac"] >= 0.6 for r in control["rows"])
