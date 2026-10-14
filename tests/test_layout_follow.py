"""Per-segment framing (2026-09-28, X4fifbLpvYs:4400 32.66-37.38 s: Boyd leaned
down-left to read for ~5 s and the one-anchor-per-Short crop left her face
295 px off-centre). Faces are measured inside each segment; the crop re-centres
only on a real move and pans, eased, inside a continuous run."""
from __future__ import annotations

from boydclips import layout
from boydclips.layout import Anchor

# The X4fi tiles and anchors, measured (manifest short_editor.tiles / anchors).
TILES = ("crop=628:348:6:186", "crop=628:348:646:186")
TOP = Anchor(0.2248, 0.4843, 0.093, 0.2351, "median", 10)
BOYD = Anchor(0.6194, 0.549, 0.1772, 0.4433, "median", 10)
TILE_MAP = {"defendant": "top", "boyd": "bottom", "verified": True}
CFG: dict = {}


def a(fx, fy=0.54):
    return Anchor(fx, fy, 0.1772, 0.4433, "yunet face", 1)


def track(segments, fx_of_t, step=0.5):
    out = []
    for s, e in segments:
        t = s + 0.25
        while t < e:
            out.append((round(t, 3), a(*fx_of_t(t))))
            t += step
    return out


def compose(segments, bottom_track, punch=None):
    n = len(segments)
    return layout.compose(["duo"] * n, punch or [False] * n, TILES, TILE_MAP, {"top": TOP, "bottom": BOYD}, CFG,
                          tracks={"top": [], "bottom": bottom_track}, segments=segments)


def boyd_x(comp, i):
    return comp["segments"][i]["bottom"]["subject_x"]


def face_in_crop(comp, i, fx, t_rel=None):
    """Where a face at tile fraction fx lands in the rendered slot of segment i
    (at t_rel seconds into the segment, following any pan)."""
    w = comp["segments"][i]["bottom"]
    cw, _h, cx, _y = layout.parse_crop(w["crop"])
    x = cx
    for p in w.get("pan") or []:
        if t_rel is not None and t_rel >= p["t1"]:
            x = p["x"]
    return (646 + fx * 628 - x) / cw * 1080


def test_x4fi_lean_segment_is_centred_on_its_own_face():
    # seg 7 upright (fx 0.617), cut, seg 8 leaning down-left (fx 0.45) - measured
    segs = [(4818.668, 4821.861), (4830.769, 4835.490)]
    tr = track(segs, lambda t: (0.617, 0.54) if t < 4825 else (0.45, 0.625))
    before = layout.compose(["duo"] * 2, [False] * 2, TILES, TILE_MAP, {"top": TOP, "bottom": BOYD}, CFG)
    after = compose(segs, tr)
    assert abs(face_in_crop(before, 1, 0.45) - 540) > 250                     # the defect, reproduced
    assert abs(face_in_crop(after, 1, 0.45) - 540) <= 40                       # fixed
    assert abs(boyd_x(after, 1) - 540) <= 40


def test_small_drift_does_not_move_the_crop():
    segs = [(0.0, 3.0), (5.0, 8.0), (10.0, 13.0)]
    tr = track(segs, lambda t: (0.62 + (0.03 if t > 4 else 0.0), 0.54))       # 3 % of the tile: noise
    comp = compose(segs, tr)
    crops = {s["bottom"]["crop"] for s in comp["segments"]}
    assert len(crops) == 1                                                      # no visible jump at the cuts
    assert not any(s["bottom"].get("pan") for s in comp["segments"])


def test_sustained_move_inside_a_continuous_run_is_an_eased_pan_not_a_jump():
    # zero-gap split at 5.0: one continuous shot; she leans at ~2 s and stays
    segs = [(0.0, 5.0), (5.0, 9.0)]
    tr = track(segs, lambda t: (0.62, 0.54) if t < 2.0 else (0.45, 0.62))
    comp = compose(segs, tr)
    s0, s1 = comp["segments"][0]["bottom"], comp["segments"][1]["bottom"]
    assert s0["pan"], "the lean must be followed inside the segment"
    assert s0["crop"].split(":")[:2] == s1["crop"].split(":")[:2]              # same zoom across the split
    move = s0["pan"][0]
    assert 0.8 <= move["t1"] - move["t0"] <= 2.0                                # eased, not a snap
    assert abs(move["subject_x"] - 540) <= 40                                   # centred after the pan
    # the second segment starts where the first one ended: no jump at the split
    end_x0 = s0["pan"][-1]["x"]
    assert layout.parse_crop(s1["crop"])[2] == end_x0
    spec = layout.Window(**{k: v for k, v in s0.items() if k in ("crop", "zoom", "subject_x", "subject_y",
                                                                   "residual_x", "notes")},
                         pan=s0["pan"]).spec
    assert spec.startswith("crop=w=") and "clip((t-" in spec and "*(3-2*" in spec


def test_one_frame_glitch_is_ignored():
    segs = [(0.0, 6.0)]
    tr = track(segs, lambda t: (0.3, 0.54) if 2.9 < t < 3.3 else (0.62, 0.54))
    comp = compose(segs, tr)
    assert not comp["segments"][0]["bottom"].get("pan")


def test_composition_checks_use_every_segment():
    segs = [(0.0, 3.0), (5.0, 8.0)]
    comp = compose(segs, track(segs, lambda t: (0.62, 0.54)))
    overlay = {"caption_center": [540, 960], "collisions": [], "overlay_collision": "PASS", "end_card": "none"}
    ok = {c["check"]: c for c in layout.composition_checks(comp, overlay)}
    assert ok["bottom_subject_centered"]["ok"]
    # negative control: one segment framed 300 px off-centre fails the check
    comp["segments"][1]["bottom"] = dict(comp["segments"][1]["bottom"], subject_x=240.0)
    bad = {c["check"]: c for c in layout.composition_checks(comp, overlay)}
    assert not bad["bottom_subject_centered"]["ok"] and bad["bottom_subject_centered"]["segment"] == 1


def test_without_tracks_the_old_single_anchor_behaviour_holds():
    comp = layout.compose(["duo"] * 3, [False] * 3, TILES, TILE_MAP, {"top": TOP, "bottom": BOYD}, CFG)
    assert len({s["bottom"]["crop"] for s in comp["segments"]}) == 1
    assert comp["follow"] is None


def test_end_card_checks_the_requested_copy_and_requires_its_presence():
    comp = compose([(0.0, 3.0)], track([(0.0, 3.0)], lambda t: (0.62, 0.54)))
    overlay = {"caption_center": [540, 960], "collisions": [], "overlay_collision": "PASS",
               "end_card": {"text": "TEXAS TRIAL TRACKER"}}
    def check():
        return next(x for x in layout.composition_checks(comp, overlay, require_end_card=True,
                    end_card_text="TEXAS TRIAL TRACKER") if x['check'] == 'end_card')
    assert check()['ok']
    overlay['end_card']['text'] = 'FULL VIDEO OUT NOW'
    assert not check()['ok']
    overlay['end_card'] = None
    assert not check()['ok']
