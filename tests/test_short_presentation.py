import copy
import json
import re
from pathlib import Path

import pytest

from boydclips import captions, layout, render
from boydclips.config import load_config


def style():
    cfg = copy.deepcopy(load_config().require("output.short.captions"))
    cfg.update(cfg.pop("rail"))
    return captions.resolve_style(cfg)


def test_red_karaoke_shows_the_whole_line_red_on_the_current_word(tmp_path):
    """Nathan 2026-09-28: "the line should already have everything then red on
    just the word theyre currently saying". The whole card is drawn from its
    first spoken word (never before); only the current word is red."""
    cfg = dict(style(), reveal_lag_s=0.0, motion="")   # the karaoke contract itself; glide adds motion tags
    assert cfg["mode"] == "karaoke"
    assert cfg["active_color"] == "&H000000FF"
    assert cfg["primary_color"] == "&H00FFFFFF"
    cards = [{"tokens": ["EIGHT", "MONTHS", "IN", "JAIL."],
              "words": [[0, "eight"], [.3, "months"], [.7, "in"], [.9, "jail."]],
              "start_s": 0, "clear_s": 1.5, "x_left": 120, "speaker": "defendant"}]
    before = copy.deepcopy(cards)
    ass = render.build_rail_ass(cards, cfg, 1.2, tmp_path / "captions.ass").read_text()
    events = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 4
    tokens = cards[0]["tokens"]
    for i, (event, a, b) in enumerate(zip(events, [0, .3, .7, .9], [.3, .7, .9, 1.2])):
        assert f",{render._ass_time(a)},{render._ass_time(b)}," in event
        text = event.split(",", 9)[-1]
        assert text.count("\\c&H000000FF") == 1
        assert f"{{\\c&H000000FF}}{tokens[i]}{{\\c&H00FFFFFF}}" in text
        assert "\\alpha&HFF&" not in text                        # nothing hidden
        assert re.sub(r"\{[^}]*\}", "", text).split() == tokens     # the whole line, every event
        assert "\\pos(120,960)" in text
    assert cards == before


def test_multiword_source_token_highlights_one_word_at_a_time(tmp_path):
    card = {"tokens": ["ALL RIGHT."], "words": [[0, "All right."]],
            "start_s": 0, "clear_s": .24, "x_left": 382}
    ass = render.build_rail_ass([card], dict(style(), reveal_lag_s=0.0, motion=""), .24, tmp_path / "captions.ass").read_text()
    assert "{\\c&H000000FF}ALL{\\c&H00FFFFFF} RIGHT." in ass
    assert "ALL {\\c&H000000FF}RIGHT.{\\c&H00FFFFFF}" in ass
    assert "0:00:00.12" in ass


def test_static_caption_mode_still_has_no_karaoke(tmp_path):
    card = {"tokens": ["EIGHT", "MONTHS"], "start_s": 0, "clear_s": 1, "x_left": 300}
    ass = render.build_rail_ass([card], dict(style(), mode="static"), 1, tmp_path / "captions.ass").read_text()
    assert ass.count("Dialogue:") == 1
    assert "\\c&H000000FF" not in ass


@pytest.mark.parametrize("enabled,limit,want", [(True, 3, [True, False, True, True]),
                                               (True, 1, [True, False, False, False]),
                                               (False, 3, [False] * 4)])
def test_punch_toggle_changes_only_presentation(enabled, limit, want):
    fixture = json.loads((Path(__file__).parent / "fixtures/payoff_moore_locked.json").read_text())
    ranges = fixture["case"]["short_segments"]
    plan = {"segments": [[r["start_s"], r["end_s"]] for r in ranges],
            "beats": [dict(role=r["beat"], speaker="unknown", **{k: r[k] for k in ("start_s", "end_s")}) for r in ranges],
            "segment_focus": ["duo"] * 4, "segment_punch": [False] * 4}
    before = copy.deepcopy(plan)
    focus, punch = layout.presentation_punch_plan(plan, {"punch_ins": {"enabled": enabled, "max_count": limit}})
    assert punch == want
    assert focus == ["boyd" if p else "duo" for p in want]
    assert plan == before
    for tile_map in [{"boyd": "bottom", "defendant": "top"}, {"boyd": "top", "defendant": "bottom"}]:
        comp = layout.compose(focus, punch, ("crop=390:348:0:0", "crop=390:348:500:0"), tile_map, {}, {})
        for seg, expected in zip(comp["segments"], want):
            assert seg["divider_y"] == 960
            assert seg["punch"] == (tile_map["boyd"] if expected else "")
            other = tile_map["defendant"]
            assert seg[other] == comp["base"][other]


def test_known_speaker_controls_punched_tile():
    plan = {"segments": [[1, 3]], "segment_focus": ["duo"], "segment_punch": [False],
            "beats": [{"role": "callout", "speaker": "defendant", "start_s": 1, "end_s": 3}]}
    assert layout.presentation_punch_plan(plan, {"punch_ins": {"enabled": True}}) == (["defendant"], [True])
