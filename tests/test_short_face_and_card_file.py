"""Three fixes from the 2026-09-28 review holds.

* bHAuH5U4NYI:8338 - the Short and vertical_source.mp4 both wrote
  end_card.ass into the review folder, so check_short read the long
  section's card (463 s). Each render now names its card after its output.
* the same Short OPENS on "So why are you using drugs...": an opening
  connector before a question is natural; check_short item 2 still flags a
  connector at an interior cut.
* sB8Y8G05m2k:2943 61.5 s - Boyd leaned into her webcam and "I'M SORRY WHAT"
  sat on her glasses. A Boyd card whose span has her eye line at the caption
  block moves under her face.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from boydclips import layout, render, render_watch
from boydclips.config import load_config

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_short  # noqa: E402

CFG = load_config()


# ------------------------------------------------------------ the end card file

def test_short_and_vertical_source_keep_separate_end_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(render, "_run", lambda cmd, cwd=None, timeout=3600: None)
    monkeypatch.setattr(render, "probe_duration", lambda p: 1.0)
    cfg = dict(CFG.require("output.short"), vertical_mode="duo_fill", watermark=False)
    win = render.plan_fill_window("crop=640:360:0:0", 1080 / 960)
    render.render_short(tmp_path / "src.mp4", 0.0, [render.Segment(0.0, 52.0)], cfg, None,
                        tmp_path / "short.mp4", tile_crops=(win, win), duo_punch=[(win, win)])
    render.render_short(tmp_path / "src.mp4", 0.0, [render.Segment(0.0, 468.0)], cfg, None,
                        tmp_path / "vertical_source.mp4", tile_crops=(win, win), duo_punch=[(win, win)])
    short_card = (tmp_path / "short_end_card.ass").read_text(encoding="utf-8")
    long_card = (tmp_path / "vertical_source_end_card.ass").read_text(encoding="utf-8")
    assert "0:00:47.00" in short_card                    # the Short's card survives the second render
    assert "0:00:47.00" not in long_card and "0:07:43.00" in long_card
    assert not (tmp_path / "end_card.ass").exists()      # the shared name is gone


def _folder(tmp_path, words, segments, card_file=None, card_start="0:00:03.50"):
    stream = [{"w": w, "t": t, "src_t": src, "e": t + 0.2} for w, t, src in words]
    plan = {"case_key": "vid:1", "beats": [{"text": " ".join(w for w, _t, _s in words)}],
            "word_stream": stream, "segments": segments, "duration_s": 4.0}
    (tmp_path / "short_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    if card_file:
        (tmp_path / card_file).write_text(
            f"[Events]\nDialogue: 2,{card_start},0:00:04.00,EndCard,,0,0,0,,FULL VIDEO OUT NOW\n", encoding="utf-8")
    return {n: (st, ev) for n, st, ev in check_short.check(str(tmp_path))}


def test_check_short_reads_the_shorts_own_end_card(tmp_path):
    words = [("why", 0.1, 10.1), ("did", 0.4, 10.4), ("you", 0.7, 10.7), ("stop", 1.0, 11.0)]
    res = _folder(tmp_path, words, [[10.0, 14.0]], "short_end_card.ass")
    assert res[7][0] == "PASS"                                            # card after the last word
    stray = tmp_path / "other"
    stray.mkdir()
    res = _folder(stray, words, [[10.0, 14.0]], "end_card.ass", card_start="0:07:43.03")
    assert res[7][0] == "UNMEASURED"                                      # another render's card is not read


# ------------------------------------------------------------ item 2: opening connectors

def test_opening_so_before_a_question_is_not_a_connector_start(tmp_path):
    words = [("so", 0.05, 10.05), ("why", 0.18, 10.18), ("are", 0.58, 10.58), ("you", 0.74, 10.74)]
    assert _folder(tmp_path, words, [[10.0, 14.0]])[2][0] == "PASS"


def test_opening_connector_on_a_fragment_still_fails(tmp_path):
    words = [("so", 0.05, 10.05), ("he", 0.18, 10.18), ("left", 0.58, 10.58), ("early", 0.74, 10.74)]
    assert _folder(tmp_path, words, [[10.0, 14.0]])[2][0] == "FAIL"


def test_interior_connector_fails_even_before_a_question(tmp_path):
    words = [("why", 0.05, 10.05), ("not", 0.3, 10.3), ("so", 2.0, 20.05), ("why", 2.2, 20.2)]
    res = _folder(tmp_path, words, [[10.0, 12.0], [20.0, 22.0]])
    assert res[2][0] == "FAIL" and "'so'" in res[2][1]


# ------------------------------------------------------------ Boyd's caption off her face

# The sB8Y 2943 bottom tile and a full-height window: canvas y = 960 + fy * 960.
TILE = "crop=612:338:18:190"
WIN = layout.Window("crop=380:338:189:190", 1.0, 540.0, 360.0, 0.0)
BELOW = layout.Box(60.0, 976.0, 960.0, 103.8, "caption_below", True)
SEGS = [(100.0, 110.0)]


def _card(side="below"):
    return {"side": side, "words": [[4.8, "I'M"], [5.1, "SORRY"], [5.4, "WHAT"]], "clear_s": 6.0,
            "tokens": ["I'M", "SORRY", "WHAT"], "x_left": 289}


def _face(eye_fy, fy=0.4, face_h=0.45):
    return [(105.0, layout.Anchor(0.5, fy, 0.3, face_h, "yunet face", 1, eye_fy))]


def test_boyd_card_moves_under_her_face_when_her_eyes_reach_the_caption(tmp_path):
    cards = [_card()]
    moved = layout.boyd_captions_off_face(cards, [WIN], TILE, _face(137 / 960), SEGS, BELOW)  # eyes at y 1097
    chin = 960 + 0.4 * 960 + 0.45 * 960 / 2
    assert moved == [{"card": 0, "y_top": round(chin + 16)}]
    ass = render.build_rail_ass(cards, {"mode": "karaoke", "font": "Anton", "font_size": 82}, 8.0,
                                tmp_path / "rail.ass")
    assert f"\\an7\\pos(289,{round(chin + 16)})" in ass.read_text(encoding="utf-8")


def test_boyd_card_stays_on_the_split_when_her_eyes_are_clear():
    cards = [_card()]
    assert layout.boyd_captions_off_face(cards, [WIN], TILE, _face(0.3), SEGS, BELOW) == []  # eyes at y 1248
    assert "y_top" not in cards[0]


def test_card_is_not_moved_into_youtubes_bottom_band_or_for_the_defendant():
    low = _face(137 / 960, fy=0.55, face_h=0.5)                      # chin at 1728, past the UI band
    assert layout.boyd_captions_off_face([_card()], [WIN], TILE, low, SEGS, BELOW) == []
    assert layout.boyd_captions_off_face([_card("above")], [WIN], TILE, _face(137 / 960), SEGS, BELOW) == []
    far = [(109.5, _face(137 / 960)[0][1])]                          # her lean is 3 s after the card
    assert layout.boyd_captions_off_face([_card()], [WIN], TILE, far, SEGS, BELOW) == []


# ------------------------------------------------------------ the watch's blur rule

def test_watch_calls_brief_webcam_motion_blur_minor_and_lasting_smear_critical():
    p = render_watch.PROMPT
    assert "MORE than\n  1 s apart" in p and "under 1 s apart" in p
    assert "so blurred or smeared a phone viewer" not in p          # the rule that held sB8Y 2943
