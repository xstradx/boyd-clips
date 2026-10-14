"""The Short, rebuilt around the banger (spec/SPEC.md §4, 2026-09-28).

One test group per defect the two auditors confirmed, each with a POSITIVE
control (the fixed behaviour) and a NEGATIVE control (the failure the check
exists to catch):

  1 duration / one editor built around the banger     7 2-4 word cards
  2 end card + whoosh, always on                      8 timing from the audio
  3 defendant top / Boyd bottom                       9 cut positions, teaser-first
  4 tiles by identity, no blind halving               10 punch-ins on key lines
  5 karaoke never early                               11 censor
  6 speakers tied to faces, sided captions            12 one live editor
"""
from __future__ import annotations

import copy
import json
import math
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from boydclips import captions, censor, cta, diarize, layout, payoff_editor as editor, readiness, render
from boydclips import short_align, short_tiles, short_validator
from boydclips.config import load_config
from boydclips.short_align import AWord

CFG = load_config()
FIXTURES = Path(__file__).parent / "fixtures"

# ----------------------------------------------------------------- fixtures

SCRIPT = [
    ("boyd", "Good morning, we are here on the motion to revoke your probation today."),
    ("boyd", "So why did you stop reporting to your probation officer for five months?"),
    ("defendant", "I thought the office would call me back and I was working every single day of the week."),
    ("boyd", "You thought they would call you, that is not how reporting works at all."),
    ("defendant", "My phone was stolen in March so I could not call anybody about my appointments."),
    ("boyd", "Your phone was stolen for five months and you never bought another phone?"),
    ("defendant", "I had to save up money first because I was paying my rent and my car."),
    ("boyd", "But you had money for the tattoo on your neck that you got in April."),
    ("defendant", "That was a gift from my cousin, he did it for free at his house."),
    ("boyd", "I do not believe a word of that story and neither does anybody in this room."),
    ("defendant", "Yes ma'am."),
    ("boyd", "Your next court date will be set by the clerk."),
    ("boyd", "I am revoking your probation and I sentence you to two years in state jail."),
    ("defendant", "Thank you."),
]


def script_words(lines=SCRIPT, t0=100.0, step=0.34, gap=0.9):
    words, speakers, starts = [], {}, []
    t = t0
    for spk, text in lines:
        starts.append(t)
        for tok in text.split():
            words.append(AWord(round(t, 3), tok, round(t + 0.25, 3)))
            speakers[len(words) - 1] = spk
            t += step
        t += gap
    return words, speakers, starts


def banger_case(flavour="caught_lie", lines=SCRIPT, first=4, last=9):
    words, speakers, starts = script_words(lines)
    end_word = [w for w in words if w.t < starts[last + 1]][-1]
    banger = {"start_s": starts[first], "end_s": end_word.t + 0.8, "score": 8, "flavour": flavour,
              "why": "fixture", "exchange": [text for _s, text in lines[first:last + 1]],
              "start_quote": " ".join(lines[first][1].split()[:6]),
              "end_quote": " ".join(lines[last][1].split()[-6:])}
    case = {"start_s": 99.0, "end_s": words[-1].t + 2.0, "banger": banger}
    return case, words, speakers


def live_caption_style():
    cfg = copy.deepcopy(CFG.require("output.short.captions"))
    cfg.update(cfg.pop("rail"))
    return captions.resolve_style(cfg)


# ================================================================ 1. the editor

def test_banger_plan_is_one_stretch_from_the_press_to_the_sentence():
    case, words, speakers = banger_case()
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.ruleset == editor.RULESET == "BANGER_SHORT_V1"
    assert plan.beats[0]["text"].startswith("So why did you stop reporting")      # Boyd's press, not the preamble
    assert plan.beats[0]["speaker"] == "boyd"
    assert plan.anchor["kind"] == "sentence" and "two years in state jail" in plan.anchor["note"]
    assert plan.beats[-1]["text"].endswith("state jail.")
    texts = " ".join(b["text"] for b in plan.beats)
    assert "Your next court date" not in texts                                      # paperwork is the one cut
    assert "Good morning" not in texts
    assert "Yes ma'am." in texts                                                    # the flow is not trimmed
    skips = [c for c in plan.interior_cuts if c["reason"] == "omitted lines"]
    assert len(skips) == 1 and "next court date" in skips[0]["text"]
    starts = [s.start_s for s in plan.segments]
    assert starts == sorted(starts)                                                 # never reordered
    first_word = next(w for w in words if w.w == "So")
    assert 0.0 <= first_word.t - plan.segments[0].start_s <= 0.1                   # no dead air at the head


# No set length (Nathan 2026-09-28: "if it fits it fits but you dont have to
# force it to a certain length"); YouTube's 3-minute maximum is the ceiling.
EXCUSES = [("defendant", "I thought the office would call me back about the appointment."),
           ("boyd", "Nobody calls you, you call them, that is how reporting works."),
           ("defendant", "My phone was broken for most of that month."),
           ("boyd", "Then you walk in the door like everybody else does.")]


def length_case(n_excuses, flavour="caught_lie", sentence=True):
    body = [("boyd", "So why did you stop reporting to your probation officer?")] + (EXCUSES * 60)[:n_excuses]
    tail = ("boyd", "I am revoking your probation and I sentence you to two years in state jail.")
    return banger_case(flavour, body + [tail if sentence else ("defendant", "Yes ma'am.")], 0, len(body) - 1)


@pytest.mark.parametrize("n,lo,hi", [(3, 18, 32), (6, 30, 42), (14, 60, 80)])
def test_a_continuous_short_with_a_hook_and_a_payoff_is_accepted_at_any_length(n, lo, hi):
    case, words, speakers = length_case(n)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert lo <= plan.duration_s <= hi                                             # ~25 s, ~36 s, ~70 s
    assert plan.interior_cuts == []                                                # ONE continuous piece
    assert plan.beats[0]["speaker"] == "boyd" and "two years" in plan.anchor["note"]
    assert editor.verify_banger(plan, words, case) == []


def test_a_short_past_youtubes_three_minutes_is_refused():
    case, words, speakers = length_case(60, flavour="visible_foolery", sentence=False)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert not plan.ok and "180 s Shorts limit" in plan.refusal
    # control: the same exchange, shorter, is a Short
    case, words, speakers = length_case(20, flavour="visible_foolery", sentence=False)
    assert editor.plan_short(case, "fx:100", words, {}, speakers=speakers).ok


def test_one_cut_skips_the_second_exchange_when_the_whole_stretch_cannot_fit():
    """The winners' one cut: the banger, then straight to the later sentence
    over an unrelated stretch (counsel, a second exchange)."""
    aside = [("other", "Your honor, the state would note the prior reports from March and April.")] * 30
    lines = ([("boyd", "So why did you stop reporting to your probation officer?")] + EXCUSES
             + aside + [("boyd", "I am revoking your probation and I sentence you to two years in state jail.")])
    case, words, speakers = banger_case("caught_lie", lines, 0, len(EXCUSES))
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    skips = [c for c in plan.interior_cuts if c["reason"] == "omitted lines"]
    assert len(skips) == 1 and "the state would note" in skips[0]["text"]
    assert "two years" in plan.anchor["note"] and plan.duration_s < 40
    assert any("second exchange" in n for n in plan.notes)
    # control: a short aside is kept - the Short stays one continuous piece
    lines = lines[:1 + len(EXCUSES)] + aside[:2] + lines[-1:]
    case, words, speakers = banger_case("caught_lie", lines, 0, len(EXCUSES))
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok and plan.interior_cuts == []


def test_no_banger_no_short():
    case, words, _s = banger_case()
    plan = editor.plan_short({k: v for k, v in case.items() if k != "banger"}, "fx:100", words)
    assert not plan.ok and "no banger" in plan.refusal


def test_visible_foolery_ends_on_the_catch_not_on_a_later_sentence():
    case, words, speakers = banger_case("visible_foolery")
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.anchor["kind"] == "catch"
    assert "neither does anybody in this room" in plan.beats[-1]["text"] or plan.beats[-1]["text"] == "Yes ma'am."
    assert "two years" not in " ".join(b["text"] for b in plan.beats)


def test_consequence_on_camera_ends_on_the_consequence_landing():
    lines = SCRIPT[:10] + [("boyd", "Deputy, could you please place the handcuffs on him right now."),
                           ("boyd", "You are going to sit in custody until you learn."),
                           ("defendant", "Yes ma'am.")] + SCRIPT[11:]
    case, words, speakers = banger_case("consequence_on_camera", lines, 4, 10)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.anchor["kind"] == "consequence" and "handcuffs" in plan.anchor["note"]
    assert "two years" not in " ".join(b["text"] for b in plan.beats)


def test_selected_opener_keeps_its_known_source_speaker():
    case, words, speakers = banger_case("visible_foolery")               # no press lookback: starts on the banger
    assert speakers[next(i for i, w in enumerate(words) if w.w == "My")] == "defendant"
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.beats[0]["speaker"] == "defendant"
    assert plan.beats[0]["text"].startswith("My")
    assert editor.verify_banger(plan, words, case, {}) is not None


def test_time_served_is_not_a_sentencing_line():
    assert editor.has_outcome("27 days.")
    assert not editor._SENTENCING.search("27 days.")
    assert editor._SENTENCING.search("I'm going to send you to eight months")


def test_verify_refuses_a_boundary_that_chops_a_word():
    case, words, speakers = banger_case()
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert editor.verify_banger(plan, words, case)                        # positive: the real plan verifies
    bad = copy.deepcopy(plan)
    w = next(w for w in words if w.w == "tattoo")
    seg = next(s for s in bad.segments if s.start_s <= w.t < s.end_s)
    seg.end_s = w.t + 0.1                                                  # inside "tattoo"
    with pytest.raises(editor.ShortPlanError):
        editor.verify_banger(bad, words, case)
    # A provisional source-region preview can reach measured alignment.
    # It does not make the chopped edit deliverable: the final default refuses.
    editor.verify_banger(bad, words, case, edges_checked=False)
    with pytest.raises(editor.ShortPlanError, match="chops the word"):
        editor.verify_banger(bad, words, case)


def test_moore_fixture_with_the_finder_record():
    snap = json.loads((FIXTURES / "payoff_moore_locked.json").read_text(encoding="utf-8"))
    words = [AWord(w["t"], w["w"]) for w in snap["words"]]
    case = {"start_s": 7723, "end_s": 8359, "banger": {
        "start_s": 7996.96, "end_s": 8158.879, "score": 7, "flavour": "caught_lie", "why": "fixture",
        "exchange": ["Boyd: That still makes no sense. I don't know who put that in her order",
                     "Defendant: Oh, she was in uh she got sick and then she went to Europe for some surgery that she had."],
        "start_quote": "doing custody agreements like that. That's insane.",
        "end_quote": "at lightam said this was a good idea."}}
    plan = editor.plan_short(case, "Y3UGSc7Cx3Q:7723", words, {})
    assert plan.ok, plan.refusal
    # the press ("So why didn't you report?") through the jail line runs past
    # 3 minutes: the rule cut opens on the banger's own first line and skips
    # the second exchange before the sentence with one cut
    assert plan.duration_s <= editor.MAX_S
    assert plan.beats[0]["text"].startswith("doing custody agreements")
    assert len([c for c in plan.interior_cuts if c["reason"] == "omitted lines"]) == 1
    assert "eight months" in plan.anchor["note"] and "Jail" in plan.anchor["note"]
    assert "27 days" not in plan.anchor["note"]


# ================================================================ the ONE validator

def evidence():
    return json.loads((FIXTURES / "short_validator_evidence.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("duration", [None, 25.0, 36.0, 70.0, 180.0])
def test_validator_passes_a_complete_short_of_any_length_up_to_three_minutes(duration):
    ev = evidence()
    if duration is not None:
        ev["duration_s"] = duration
    assert short_validator.problems(ev) == []


@pytest.mark.parametrize("damage,needle", [
    (lambda e: e.update(duration_s=9.9), "outside 10-180"),
    (lambda e: e.update(duration_s=180.5), "outside 10-180"),
    (lambda e: e["layout"].update(top="boyd", bottom="defendant"), "Boyd on the bottom"),
    (lambda e: e["layout"].update(mode="blur_pad"), "50/50 stack"),
    (lambda e: e["boyd_identity"].update(median_cosine=0.30), "unverified"),
    (lambda e: e["boyd_identity"].update(verified=False), "unverified"),
    (lambda e: e["end_card"].update(text_present=False), "end card is missing"),
    (lambda e: e["end_card"].update(whoosh_audible=False), "whoosh is not audible"),
])
def test_validator_refuses_each_violation(damage, needle):
    ev = evidence()
    damage(ev)
    probs = short_validator.problems(ev)
    assert probs and any(needle in p for p in probs), probs


def test_readiness_runs_the_same_validator(tmp_path, monkeypatch):
    from test_daily_v1_readiness import allow_video_probe, make_bundle
    allow_video_probe(monkeypatch)
    manifest_path, _longform, _short = make_bundle(tmp_path)
    assert readiness.validate_candidate_bundle(manifest_path)["ready"] is True          # positive
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["short_editor"]["validator"]["evidence"]["layout"]["bottom"] = "defendant"     # Boyd on top
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    readiness.stamp_manifest(manifest_path)
    with pytest.raises(readiness.ReadinessError, match="Short validator"):
        readiness.validate_candidate_bundle(manifest_path)


# ================================================================ 2. the end card

def test_end_card_needs_the_real_whoosh(tmp_path):
    plan = cta.end_card_plan(CFG.require("output.short"), 52.0)
    assert plan["text"] == "FULL VIDEO OUT NOW" and plan["start_s"] == 47.0 and plan["end_s"] == 52.0
    assert Path(plan["whoosh"]["path"]).name == "whoosh.wav"
    missing = dict(CFG.require("output.short"), end_card={"whoosh": {"path": str(tmp_path / "gone.wav")}})
    with pytest.raises(FileNotFoundError, match="whoosh"):
        cta.end_card_plan(missing, 52.0)


def test_render_short_always_burns_the_card_and_mixes_the_whoosh(tmp_path, monkeypatch):
    captured = []
    monkeypatch.setattr(render, "_run", lambda cmd, cwd=None, timeout=3600: captured.append((cmd, cwd)))
    monkeypatch.setattr(render, "probe_duration", lambda p: 1.0)
    cfg = dict(CFG.require("output.short"), vertical_mode="duo_fill", watermark=False)
    segs = [render.Segment(1.0, 30.0), render.Segment(31.0, 54.0)]          # 52 s: the card from 47 s
    win = render.plan_fill_window("crop=640:360:0:0", 1080 / 960)
    render.render_short(tmp_path / "src.mp4", 0.0, segs, cfg, None, tmp_path / "short.mp4",
                        tile_crops=(win, win), duo_punch=[(win, win), (win, win)])
    cmd, cwd = captured[-1]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert "ass=short_end_card.ass" in graph                                   # the card, burned in the same pass
    assert any(str(a).endswith("whoosh.wav") for a in cmd)               # the wrapper's real whoosh
    assert "adelay=47000" in graph and "amix=inputs=2" in graph          # mixed at the card's start
    assert "[aend]" in cmd                                               # the mixed audio is what ships
    card = (Path(cwd) / "short_end_card.ass").read_text(encoding="utf-8")
    assert "FULL VIDEO OUT NOW" in card and "0:00:47.00" in card


def _write_wav(path: Path, y: np.ndarray, sr: int = 48000) -> Path:
    pcm = (np.clip(y, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def test_whoosh_is_found_in_the_audio_only_when_it_is_there(tmp_path):
    plan = cta.end_card_plan(CFG.require("output.short"), 8.0)            # card from 3.0 s
    wh = plan["whoosh"]
    ref = cta._pcm(Path(wh["path"]), wh["trim_start_s"], wh["trim_end_s"] - wh["trim_start_s"])
    rng = np.random.default_rng(7)
    base = 0.03 * rng.standard_normal(8 * 48000)
    with_whoosh = base.copy()
    at = int(3.0 * 48000)
    with_whoosh[at:at + len(ref)] += ref * 10 ** (-2 / 20)
    yes = cta.verify_whoosh(_write_wav(tmp_path / "yes.wav", with_whoosh), plan)
    no = cta.verify_whoosh(_write_wav(tmp_path / "no.wav", base), plan)
    assert yes["audible"] and abs(yes["lag_s"]) <= 0.01 and yes["ncc_peak"] > 0.8
    assert not no["audible"]


# ================================================================ 3. defendant top, Boyd bottom

def test_composition_requires_defendant_top_boyd_bottom_and_the_card():
    style = live_caption_style()
    tiles = ("crop=634:348:6:186", "crop=628:348:646:186")                   # (defendant, boyd)
    good_map = {"defendant": "top", "boyd": "bottom", "verified": True, "source": "identity"}
    comp = layout.compose(["duo"], [False], tiles, good_map, {}, {})
    card = cta.end_card_plan(CFG.require("output.short"), 50.0)
    overlay = layout.overlay_layout(style, {}, (119.0, 70.0), sides=True, end_card=card)
    checks = {c["check"]: c["ok"] for c in layout.composition_checks(comp, overlay, require_end_card=True)}
    assert checks["defendant_top_boyd_bottom"] and checks["end_card"] and checks["caption_sides"]
    assert "caption_center_y" not in checks                                  # the "ON the seam" gate is gone
    bad = layout.compose(["duo"], [False], tiles[::-1], {"defendant": "bottom", "boyd": "top", "verified": True}, {}, {})
    bad_checks = {c["check"]: c["ok"] for c in layout.composition_checks(bad, overlay, require_end_card=True)}
    assert not bad_checks["defendant_top_boyd_bottom"]
    unverified = layout.compose(["duo"], [False], tiles, dict(good_map, verified=False), {}, {})
    unverified_checks = {c["check"]: c["ok"] for c in layout.composition_checks(unverified, overlay, require_end_card=True)}
    assert not unverified_checks["defendant_top_boyd_bottom"]
    no_card = layout.overlay_layout(style, {}, (119.0, 70.0), sides=True)
    assert not {c["check"]: c["ok"] for c in layout.composition_checks(comp, no_card, require_end_card=True)}["end_card"]


# ================================================================ 4. tiles by identity

def _grays_two_cameras(n=4, w=1280, h=360, seam=640):
    ys, xs = np.mgrid[0:h, 0:w]
    out = []
    rng = np.random.default_rng(3)
    for _ in range(n):
        left = 60 + 0.2 * ys + rng.normal(0, 1, (h, w))
        right = 200 - 0.1 * xs + rng.normal(0, 1, (h, w))
        out.append(np.where(xs < seam, left, right).clip(0, 255).astype(np.uint8))
    return out


def _grays_one_camera(n=4, w=1280, h=720):
    ys, xs = np.mgrid[0:h, 0:w]
    rng = np.random.default_rng(4)
    return [(40 + 0.1 * xs + 0.05 * ys + rng.normal(0, 1, (h, w))).clip(0, 255).astype(np.uint8) for _ in range(n)]


def test_a_seam_is_found_between_two_cameras_and_never_inside_one():
    assert short_tiles.find_seam(_grays_two_cameras(), short_tiles.Tile(0, 0, 1280, 360)) in (639, 640, 641)
    assert short_tiles.find_seam(_grays_one_camera(), short_tiles.Tile(0, 0, 1280, 720)) is None


def test_detect_tile_crops_does_not_halve_a_single_camera(monkeypatch):
    monkeypatch.setattr(render, "probe_dimensions", lambda p: (1280, 720))
    monkeypatch.setattr(render, "detect_tile_grid", lambda *a, **k: [])
    monkeypatch.setattr(render, "_content_boxes", lambda *a, **k: [(0, 639, 0, 719)] * 5)
    one = np.stack(_grays_one_camera())
    monkeypatch.setattr(render, "_gray_stack", lambda *a, **k: (one, 1280, 720))
    assert render.detect_tile_crops(Path("x.mp4")) is None                              # negative: one picture
    two = np.stack([np.vstack([g, g]) for g in _grays_two_cameras()])
    monkeypatch.setattr(render, "_gray_stack", lambda *a, **k: (two, 1280, 720))
    assert render.detect_tile_crops(Path("x.mp4")) is not None                          # positive: a real seam


def test_the_zoom_logo_is_cut_out_of_a_tile():
    box = short_tiles.logo_box(1280, 720)
    t = short_tiles.exclude_logo(short_tiles.Tile(640, 360, 640, 360), box)
    assert t.x + t.w <= box[0] or t.y + t.h <= box[1]
    far = short_tiles.Tile(0, 0, 640, 360)
    assert short_tiles.exclude_logo(far, box) == far


@pytest.mark.parametrize("label,excluded", [
    ("AttyMLissChristian", True), ("Atty MLiss Christian", True), ("Witness", True),
    ("Attorney John Smith", True), ("Interpreter", True),
    ("187TH DC", False), ("187th court", False), ("RC CURTIS", False), ("Mario Moreno", False),
])
def test_name_labels_exclude_counsel_and_witnesses_only(label, excluded):
    hit = bool(short_tiles.NON_DEFENDANT_LABEL.search(label)) and not short_tiles.COURTROOM_LABEL.search(label)
    assert hit == excluded


class _FakeIdentity:
    COSINE_SAME = 0.363

    def __init__(self, boyd_x_min: float | None):
        self.boyd_x_min = boyd_x_min

    def load_reference(self):
        return np.ones((1, 4))

    def faces_in(self, frame, score=0.6):
        return [[100.0, 100.0, 80.0, 80.0, 0.9], [800.0, 100.0, 80.0, 80.0, 0.9], [300.0, 500.0, 60.0, 60.0, 0.9]]

    def embed(self, frame, row):
        return np.array([row[0], 0, 0, 0])

    def score_against(self, vec, ref):
        return 0.7 if self.boyd_x_min is not None and vec[0] >= self.boyd_x_min else 0.1


def _patch_tiles(monkeypatch, fake, tiles, labels=None):
    monkeypatch.setattr(short_tiles, "_identity", lambda: fake)
    monkeypatch.setattr(short_tiles, "grab_frames",
                        lambda src, times: [(t, np.zeros((720, 1280, 3), np.uint8)) for t in times])
    monkeypatch.setattr(short_tiles, "measure_tiles", lambda src, grays: (tiles, "grid", []))
    monkeypatch.setattr(short_tiles.render, "probe_dimensions", lambda p: (1280, 720))
    labels = labels or {}
    monkeypatch.setattr(short_tiles, "_label_text", lambda frame, tile: labels.get(tile.x, ""))


def test_boyd_is_found_by_her_face_and_stacked_on_the_bottom(monkeypatch):
    left, right = short_tiles.Tile(0, 0, 640, 360), short_tiles.Tile(640, 0, 640, 360)
    _patch_tiles(monkeypatch, _FakeIdentity(boyd_x_min=640), [left, right])
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert res.ok, res.refusal
    assert res.boyd == right and res.defendant == left                   # Boyd was on the RIGHT ...
    assert res.crops == (left.crop, right.crop)                           # ... and is stacked on the BOTTOM
    assert res.tile_map["boyd"] == "bottom" and res.tile_map["verified"]
    # the same faces with Boyd on the LEFT: still bottom, never "left on top"
    _patch_tiles(monkeypatch, _FakeIdentity(boyd_x_min=0), [left, right])
    monkeypatch.setattr(_FakeIdentity, "score_against",
                        lambda self, vec, ref: 0.7 if vec[0] < 640 and vec[0] < 200 else 0.1)
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert res.ok and res.boyd == left and res.crops == (right.crop, left.crop)


def test_an_unrecognised_judge_is_a_refusal_not_a_default_side(monkeypatch):
    _patch_tiles(monkeypatch, _FakeIdentity(boyd_x_min=None),
                 [short_tiles.Tile(0, 0, 640, 360), short_tiles.Tile(640, 0, 640, 360)])
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert not res.ok and "not recognised" in res.refusal


def test_the_defendant_is_the_person_talking_not_the_attorney(monkeypatch):
    atty, boyd, court = (short_tiles.Tile(0, 0, 640, 360), short_tiles.Tile(640, 0, 640, 360),
                         short_tiles.Tile(200, 400, 640, 300))
    _patch_tiles(monkeypatch, _FakeIdentity(boyd_x_min=640), [atty, boyd, court], labels={0: "AttyMLissChristian"})
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert res.ok and res.defendant == court                             # the attorney is excluded by label
    # two unlabelled candidates: speaking activity decides, or the Short is refused
    _patch_tiles(monkeypatch, _FakeIdentity(boyd_x_min=640), [atty, boyd, court])
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert not res.ok and "ambiguous" in res.refusal
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6],
                               speech_activity=lambda boyd_face, faces: {0: -0.4, 2: 0.9})
    assert res.ok and res.defendant == court and "speaking activity" in res.defendant_method


class _LecternIdentity(_FakeIdentity):
    """WQMMqJp9s0g:4321: Boyd alone on the left; in the courtroom tile counsel
    stands LEFT of the defendant (fx 0.26 vs 0.58), faces the same size."""

    def faces_in(self, frame, score=0.6):
        return [[100.0, 100.0, 80.0, 80.0, 0.9], [779.0, 150.0, 54.0, 70.0, 0.9], [984.0, 150.0, 54.0, 70.0, 0.9]]

    def score_against(self, vec, ref):
        return 0.7 if vec[0] < 640 else 0.1


def test_the_defendant_face_is_the_lectern_face_that_speaks(monkeypatch):
    boyd, court = short_tiles.Tile(0, 0, 640, 360), short_tiles.Tile(640, 0, 640, 360)
    _patch_tiles(monkeypatch, _LecternIdentity(boyd_x_min=0), [boyd, court])
    speaks = lambda boyd_face, faces: {k: (1.8 if f[0] > 900 else -0.1) for k, f in faces.items()}  # noqa: E731
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6], speech_activity=speaks)
    assert res.ok and res.defendant == court
    assert res.defendant_face[0] == 984.0 and any("speaks while Boyd is silent" in n for n in res.notes)
    # controls: no lip evidence, or lips that do not separate them -> the
    # lectern rule (left of two), which is what framed counsel here
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert res.ok and res.defendant_face[0] == 779.0
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6],
                               speech_activity=lambda boyd_face, faces: {k: 0.5 for k in faces})
    assert res.ok and res.defendant_face[0] == 779.0


def test_the_short_follows_the_identified_face_not_the_lectern_rule():
    from boydclips.pipeline import nearest_face
    rect = (620, 338, 644, 190)
    counsel = (55.0, 0.26, 0.41, 0.089, 0.21)
    defendant = (54.0, 0.58, 0.42, 0.087, 0.20)
    ref = (976.0, 298.0, 52.0, 68.0)                                     # fx 0.58 in the tile
    assert nearest_face([counsel, defendant], ref, rect) == defendant
    # she is not detected in this frame: no sample, never counsel's face
    assert nearest_face([counsel], ref, rect) is None
    gallery = (15.0, 0.55, 0.60, 0.024, 0.05)
    assert nearest_face([gallery, counsel], ref, rect) is None


# ================================================================ 5. karaoke reveal

def test_reveal_checker_is_karaoke_aware_with_both_controls():
    import sys
    tools = str(Path(__file__).resolve().parents[1] / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import check_reveal
    assert check_reveal.selftest() == 0


# ================================================================ 6. speakers and sides

def test_voices_are_named_by_boyds_lips_not_by_who_talks_most():
    rng = np.random.default_rng(1)
    a, b = rng.normal(size=192), rng.normal(size=192)
    X = np.vstack([a + 0.05 * rng.normal(size=(60, 192)), b + 0.05 * rng.normal(size=(20, 192))])
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    centres = np.arange(80) * 0.5
    lip_t = centres
    lip = np.where(np.arange(80) >= 60, 2.0, -1.5)                      # Boyd's lips move in the SMALLER cluster
    labels, rec = diarize.label_windows(centres, X, lip_t, lip)
    assert list(labels[60:]) == ["boyd"] * 20 and list(labels[:60]) == ["defendant"] * 60
    # the old rule would have called the bigger cluster Boyd
    assert (np.array(labels) == "boyd").sum() < (np.array(labels) == "defendant").sum()
    flat, rec2 = diarize.label_windows(centres, X, lip_t, np.zeros(80))
    assert set(flat) == {"unknown"} and "unverified" in rec2


def test_a_diarisation_failure_is_recorded_not_skipped(monkeypatch):
    words = [AWord(10.0 + 0.3 * k, w, 10.25 + 0.3 * k) for k, w in enumerate("why did you do that".split())]
    t = np.arange(0, 20, 0.1) + 5.0
    monkeypatch.setattr(diarize, "face_motion", lambda *a, **k: (t, np.where((t > 9.9) & (t < 11.6), 5.0, 0.1)))

    def boom(*a, **k):
        raise RuntimeError("no torch here")
    monkeypatch.setattr(diarize, "_ecapa_windows", boom)
    att = diarize.attribute_words(Path("x.mp4"), 0.0, words, range(len(words)), (5.0, 25.0),
                                  (0, 0, 10, 10), (20, 0, 10, 10))
    assert att.record["diarization"]["ok"] is False and "no torch" in att.record["diarization"]["error"]
    assert "lip motion" in att.method
    assert set(att.labels.values()) == {"boyd"}                          # Boyd's lips carry it alone


def test_cards_carry_their_speakers_side():
    style = dict(live_caption_style(), side_by_speaker={"defendant": "above", "boyd": "below"})   # the sided rail (glide centres everything since 2026-10-05)
    stream = [{"i": k, "t": 0.3 * k, "w": w, "speaker": s} for k, (w, s) in enumerate(
        [("Why", "boyd"), ("did", "boyd"), ("you", "boyd"), ("go?", "boyd"),
         ("Because", "defendant"), ("I", "defendant"), ("was", "defendant"), ("late.", "defendant")])]
    cards = captions.plan_captions(stream, style)["cards"]
    assert {c["speaker"]: c["side"] for c in cards} == {"boyd": "below", "defendant": "above"}
    assert captions.caption_side("unknown", style) == "center"
    assert captions.caption_side("boyd", {}) == "center"                  # the historical rail stays on the seam


def test_caption_side_boxes_sit_either_side_of_the_split():
    above, below = layout.caption_side_boxes(live_caption_style())
    assert above.y2 <= 960 <= below.y and above.y2 > 880 and below.y < 1040


# ================================================================ 7. 2-4 word cards

def _stream(text, speaker="boyd", step=0.28):
    return [{"i": k, "t": round(step * k, 3), "w": w, "speaker": speaker} for k, w in enumerate(text.split())]


def test_live_cards_are_two_to_four_words():
    style = live_caption_style()
    assert (style["min_words"], style["max_words"], style["hard_max_words"]) == (2, 4, 4)
    res = captions.plan_captions(_stream("Okay. So why did you stop reporting to your probation officer for five "
                                         "months when reporting is so easy? I just find all of this very strange."),
                                 style)
    sizes = [c["end"] - c["start"] for c in res["cards"]]
    assert sizes and all(2 <= n <= 4 for n in sizes), sizes
    gates = {g["gate"]: g["ok"] for g in captions.kinetic_qc(res["cards"], res["display"], style,
                                                             res["hard_breaks"], res["audit"])}
    assert gates["CARD_WORDS"]


def test_card_words_gate_fails_a_one_word_card():
    style = live_caption_style()
    stream = _stream("Okay. So why did you do that?")
    old = captions.plan_captions(stream, dict(style, forbid_single_word_cards=False, min_words=3, max_words=7,
                                              hard_max_words=9))
    assert any(c["end"] - c["start"] == 1 for c in old["cards"])          # the old planner makes "OKAY." alone
    gates = {g["gate"]: g for g in captions.kinetic_qc(old["cards"], old["display"], style, [], old["audit"])}
    assert not gates["CARD_WORDS"]["ok"]


def test_a_genuinely_lone_word_may_stand_alone():
    style = live_caption_style()
    stream = [{"i": 0, "t": 0.0, "w": "Why?", "speaker": "boyd"},
              {"i": 1, "t": 0.5, "w": "No.", "speaker": "defendant"},
              {"i": 2, "t": 1.0, "w": "Tell", "speaker": "boyd"}, {"i": 3, "t": 1.3, "w": "me", "speaker": "boyd"}]
    res = captions.plan_captions(stream, style)
    assert [c["end"] - c["start"] for c in res["cards"]] == [1, 1, 2]
    assert {g["gate"]: g["ok"] for g in captions.kinetic_qc(res["cards"], res["display"], style, [], res["audit"])}["CARD_WORDS"]


def test_fallback_chunks_never_string_out_single_words():
    stream = _stream("a b c d e f g")
    cards = captions._fallback_cards(stream, [w["w"] for w in stream], 0, 7, set(), live_caption_style())
    assert [c.end - c.start for c in cards] == [4, 3]
    assert [c.end - c.start for c in captions._fallback_cards(stream, [w["w"] for w in stream], 0, 7, {3},
                                                              live_caption_style())] == [3, 4]


# ================================================================ 8. timing from the audio

def test_measured_times_replace_caption_starts_and_fall_back_to_one_offset():
    words = [SimpleNamespace(t=10.0 + k, w=w) for k, w in enumerate("so why did you stop reporting".split())]
    heard = [{"s": 9.8 + k, "e": 10.1 + k, "w": w} for k, w in enumerate("so why did you stop reporting".split())]
    heard[3] = {"s": 12.7, "e": 13.0, "w": "ya"}                          # one word the aligner heard differently
    matched = short_align.match(words, range(6), heard)
    out, rec = short_align.apply(words, range(6), matched)
    assert rec["matched"] == 5 and not rec["fallback"]
    assert out[1].t == pytest.approx(10.8) and out[1].aligned and out[1].e == pytest.approx(11.1)
    assert out[3].t == pytest.approx(12.8) and not out[3].aligned         # local offset of its neighbours
    few = short_align.apply(words, range(6), {0: (9.8, 10.1)})
    assert few[1]["fallback"] and "per-stream offset" in few[1]["method"]


# ================================================================ 9. cuts by stream position

def test_cut_positions_survive_a_teaser_first_stream_and_no_card_crosses_a_cut():
    style = live_caption_style()
    words = "five years in prison why did you stop reporting to them at all".split()
    idx = [900, 901, 902, 903] + list(range(100, 110))                   # teaser first: bigger source indices
    stream = [{"i": i, "t": round(0.3 * k + (0.5 if k >= 4 else 0), 3), "w": w, "speaker": "boyd"}
              for k, (i, w) in enumerate(zip(idx, words))]
    res = captions.plan_captions(stream, style, [4, 9])
    assert res["hard_breaks"] == [4, 9]
    for c in res["cards"]:
        assert not any(c["start"] < h < c["end"] for h in (4, 9)), c["text"]
    # the old source-index mapping would have put the body's first cut on the teaser
    assert captions.map_hard_breaks([100], res["audit"]) == set()


def test_editor_hard_breaks_skip_zero_gap_punch_splits():
    plan = SimpleNamespace(segments=[render.Segment(0.0, 2.0), render.Segment(2.0, 4.0), render.Segment(6.0, 8.0)])
    stream = [{"t": t} for t in (0.1, 1.0, 2.1, 3.0, 4.2, 5.0)]
    assert editor.caption_hard_breaks(plan, stream) == {4}


# ================================================================ 10. punch-ins on the key lines

def test_punch_ins_fire_on_the_banger_key_lines_on_the_speakers_tile():
    plan = {"segments": [[0, 3], [3, 6], [6, 9], [9, 12]],
            "beats": [{"start_s": 0.2, "end_s": 2.8, "key": True, "punch_speaker": "boyd"},
                      {"start_s": 3.1, "end_s": 5.9, "key": False, "punch_speaker": "defendant"},
                      {"start_s": 6.2, "end_s": 8.8, "key": True, "punch_speaker": "defendant"}]}
    focus, punch = layout.banger_punch_plan(plan, {"punch_ins": {"enabled": True, "max_count": 3}})
    assert punch == [True, False, True, False] and focus[0] == "boyd" and focus[2] == "defendant"
    comp = layout.compose(focus, punch, ("crop=634:348:6:186", "crop=628:348:646:186"),
                          {"defendant": "top", "boyd": "bottom"}, {}, {})
    assert [s["punch"] for s in comp["segments"]] == ["bottom", "", "top", ""]      # Boyd's zoom on HER tile
    off = layout.banger_punch_plan(plan, {"punch_ins": {"enabled": False}})
    assert off[1] == [False] * 4
    # the old planner found no punch-ins on an automatic plan (it wanted press/callout/outcome beats)
    old = layout.presentation_punch_plan(dict(plan, segment_focus=["duo"] * 4, segment_punch=[False] * 4,
                                              beats=[dict(b, role="hook") for b in plan["beats"]]),
                                         {"punch_ins": {"enabled": True}})
    assert old[1] == [False] * 4


def test_the_banger_plan_marks_key_lines_on_whole_segments():
    case, words, speakers = banger_case()
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    keys = [b for b in plan.beats if b["key"]]
    assert 1 <= len(keys) <= 3
    focus, punch = layout.banger_punch_plan(plan.as_dict(), {"punch_ins": {"enabled": True, "max_count": 3}})
    assert sum(punch) >= len(keys)
    assert any(f == "defendant" for f in focus) and any(f == "boyd" for f in focus)


# ================================================================ 11. censor

@pytest.mark.parametrize("raw,shown", [
    ("[ __ ]", "****"), ("what the [ __ ] you", "what the **** you"),
    ("Hancock", "Hancock"), ("Dickson", "Dickson"), ("Cockrell", "Cockrell"), ("Babcock", "Babcock"),
    ("Hitchcock", "Hitchcock"), ("dick", "d***"), ("cocksucker", "c***sucker"), ("bullshit", "bulls***"),
    ("motherfucking", "m*********ing"), ("prickly", "prickly"),
])
def test_censor_keeps_the_bleep_and_the_surnames(raw, shown):
    assert censor.censor(raw) == shown


def test_the_bleep_is_a_caption_word_not_a_sound_cue():
    assert render.strip_caption_artifact("[ __ ]") == "****"
    assert render.strip_caption_artifact("[Music]") == ""
    assert not censor.has_profanity("[ __ ]")


def test_mild_words_are_left_as_they_were_for_nathan_to_decide():
    """Recorded current behaviour, not a policy: these are NOT censored."""
    for word in ("ass", "damn", "hell", "piss", "hoe"):
        assert censor.censor(word) == word


# --- the example-driven brain edit (spec/REVERSE_EDIT.md stage 4) -------------

def _mk_lines(n=30, secs=3.0):
    from boydclips.payoff_editor import _Line, _Token
    return [_Line([_Token(i, i * 4.0, i * 4.0 + secs, f"You used a crowbar {i}.")], 0) for i in range(n)]


def _dur_of(lines):
    return lambda ids: sum(lines[k].end - lines[k].start for k in ids)


def test_the_brain_picks_its_own_opening_and_ending():
    """v12: the rule editor's opener/ending are no longer forced into the
    brain's cut (they pulled a sentence line minutes away into the crowbar
    Short); the rows carry no rule hints."""
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    seen = []
    pick = {"keep": list(range(4, 14)), "hook_line": 4, "reason": "cut like example 1"}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: seen.extend(rows) or pick, lines, set(range(2, 20)), 2,
                                  19, 0, None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert kept == set(range(4, 14)) and "brain (" in note
    assert seen and all(set(r) == {"n", "speaker", "seconds", "text", "start_s", "end_s"} for r in seen)
    assert all(r["start_s"] < r["end_s"] for r in seen)  # source coordinates, not rule-editor hints


def test_pacing_counts_story_cuts_not_trimmed_pauses():
    """A skipped line is a story cut; a pause trimmed inside adjacent lines
    is not (bHAuH5U4NYI:8338: counting trims rejected every brain cut)."""
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    adjacent = {"keep": list(range(2, 17)), "hook_line": 2, "reason": "y", "overrides": []}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: adjacent, lines, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert "brain (" in note
    choppy = {"keep": [2, 4, 6, 8, 10, 12, 14, 16], "hook_line": 2, "reason": "y", "overrides": []}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: choppy, lines, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert "cuts inside 10 s" in note


def test_a_stretch_never_starts_mid_sentence():
    """v7 opened a stretch on 'is to be no contact with'. Since 2026-10-04 the brain's cut takes the
    sentence's start (line 18) instead of being rejected for it (pKdJDrkhCsg:7375 shipped an 18 s rule cut)."""
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    lines[18].words[-1].w = "there is"                               # no sentence end, 1 s before 19
    pick = {"keep": list(range(2, 17)) + [19], "hook_line": 2, "reason": "y"}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert {18, 19} <= kept and "brain (" in note
    # negative control: without the repair the same pick is rejected for the mid-sentence start
    orig = pe._repair_stretch_edges
    pe._repair_stretch_edges = lambda *a, **k: None
    try:
        kept, note, _, _cold = pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 20)), 2, 19, 0,
                                   None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    finally:
        pe._repair_stretch_edges = orig
    assert kept == set(range(2, 20)) and "mid-sentence" in note


def test_a_short_skipped_answer_joins_two_stretches_but_a_choppy_pick_is_still_rejected():
    """pKdJDrkhCsg:7375: two stretches split only by a 1 s "Yes, ma'am." count as one."""
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    for k in (5, 9, 13):
        lines[k].words[-1].e = lines[k].words[-1].t + 1.0           # a 1 s answer between stretches
    pick = {"keep": [2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15, 16], "hook_line": 2, "reason": "y"}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert kept == set(range(2, 17)) and "brain (" in note
    plain = _mk_lines()
    choppy = {"keep": [2, 4, 6, 8, 10, 12, 14, 16], "hook_line": 2, "reason": "y"}   # 3 s lines skipped
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: choppy, plain, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(plain), editor.MIN_S, editor.MAX_S)
    assert "cuts inside 10 s" in note


def test_brain_cut_out_of_length_falls_back_to_rules():
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    rule = set(range(2, 20))
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: {"keep": [2, 3], "hook_line": 2, "reason": "", "overrides":
                                                  ["ending: short"]},
                               lines, rule, 2, 19, 0, None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert kept == rule and "rule cut (brain cut rejected" in note


def test_dangling_choice_is_never_an_ending():
    from boydclips import payoff_editor as pe
    assert pe._DANGLING.search("I will sentence him to three years in prison or")
    assert not pe._DANGLING.search("I will sentence him to three years in prison.")
    lines = _mk_lines()
    lines[19].words[-1].w = "or"
    pick = {"keep": list(range(2, 20)), "hook_line": 2, "reason": "y", "overrides": []}
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 18)), 2, 17, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    # the thought is finished with the next line instead of ending on "or"
    assert (max(kept) > 19 and "brain" in note) or (kept == set(range(2, 18)) and "mid-choice" in note)


def test_a_choice_split_before_its_or_is_completed_not_cut_in_half():
    """Crowbar 2ke8yWbgfnk:5258, rule cut: the caption broke "three years in
    prison" / "or I'll continue him ...", and the Short ended on a sentence
    he never got."""
    body = [("boyd", "So why did you stop reporting to your probation officer?")] + EXCUSES
    lines = body + [("boyd", "I will sentence him to three years in prison"),
                    ("boyd", "or I'll continue him and he can go to the program.")]
    case, words, speakers = banger_case("caught_lie", lines, 0, len(body) - 1)
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert plan.ok, plan.refusal
    assert plan.beats[-1]["text"].startswith("or I'll continue him")
    assert "three years in prison" in plan.anchor["note"] and "or I'll continue" in plan.anchor["note"]


def test_brain_plans_first_and_the_viewer_pass_is_advisory():
    """keep must be the lines of the brain's own beats. The viewer pass is
    recorded but never forces a re-plan: it scored the rivals' winners a median
    5/10 (the 6.3M-view Short 3/10) and re-plans made our cuts longer."""
    from boydclips import payoff_editor as pe
    lines = _mk_lines()
    beats = {"viewer_question": "what did he do?", "why_they_stay": "x",
             "beats": [{"job": "hook", "lines": [2, 3]}, {"job": "payoff", "lines": list(range(4, 17))}]}
    good = {"strategy": beats, "keep": list(range(2, 17)), "hook_line": 2, "reason": "y", "overrides": []}
    calls = []
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: calls.append(err) or good, lines, set(range(2, 20)), 2, 19,
                               0, None, _dur_of(lines), editor.MIN_S, editor.MAX_S,
                               watch=lambda rows: {"score": 3, "swipe_at": "3", "why": "slow"})
    assert "viewer 3/10" in note and len(calls) == 1          # recorded, not obeyed
    missing = dict(good, strategy=dict(beats, beats=[{"job": "hook", "lines": [2, 3, 17]}]),
                   keep=list(range(2, 17)))
    kept, note, _, _cold = pe._brain_cut(lambda rows, err: missing, lines, set(range(2, 20)), 2, 19, 0,
                               None, _dur_of(lines), editor.MIN_S, editor.MAX_S)
    assert "rule cut" in note and "your own beats" in note


def test_the_plan_records_the_story_packaging_sells():
    """One plan: the Short's question, hook and payoff ride on the plan so the
    titles and covers (locked_packaging.produce) sell that story."""
    case, words, speakers = banger_case()
    rule = editor.plan_short(case, "fx:100", words, {}, speakers=speakers)
    assert rule.ok and rule.story["viewer_question"] == ""            # no brain: no question
    assert rule.story["hook_line"] == rule.beats[0]["text"]
    assert "two years in state jail" in rule.story["payoff_line"]

    rule_texts = {b["text"] for b in rule.beats}

    def choose(rows, err):
        keep = [r["n"] for r in rows if r["text"] in rule_texts]
        return {"strategy": {"viewer_question": "why did he stop reporting?", "why_they_stay": "x",
                             "beats": [{"job": "hook", "lines": keep[:1]}, {"job": "catch", "lines": keep[1:-1]},
                                       {"job": "payoff", "lines": keep[-1:]}]},
                "keep": keep, "hook_line": keep[0], "reason": "y", "overrides": []}

    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=choose)
    assert plan.ok, plan.refusal
    assert plan.story["viewer_question"] == "why did he stop reporting?"
    assert plan.story["hook_line"] == plan.beats[0]["text"]
    assert plan.story["payoff_line"] == plan.beats[-1]["text"]
    assert plan.as_dict()["story"] == plan.story


def test_endings_are_statements_not_fragments_or_questions():
    """bHAuH5U4NYI:8338 ended on "and you can't"; h0UH9b8ymco:2000 on a
    probation question. Real payoffs pass."""
    from boydclips import payoff_editor as pe
    assert pe._FRAGMENT_END.search("and you can't")
    assert pe._QUESTION_START.match("yes all right so again is there anything that you need")
    for good in ("because I'm going to extend you", "Not when it's closed.",
                 "So you're not doing anything except having children and breaking into apartments."):
        assert not pe._FRAGMENT_END.search(good) and not pe._QUESTION_START.match(good)


def test_mumbled_lines_are_never_offered_to_the_edit():
    """bHAuH5U4NYI:8338: 'this this curent um positive testing' sat between
    Boyd's question and 'I was just a little stressed out'."""
    from types import SimpleNamespace as W
    from boydclips import payoff_editor as pe

    def line(text, heard=True):
        ws = [W(t=i, e=i + 0.2, w=w, aligned=heard) for i, w in enumerate(text.split())]
        return pe._Line([pe._Token(i, w.t, w.e, w.w) for i, w in enumerate(ws)], 0, True), ws
    mumble, ws = line("this this curent um positive testing")
    assert pe._mumbled(mumble, ws)
    answer, ws = line("I was just a little stressed out so I did take a")
    assert not pe._mumbled(answer, ws)
    unheard, ws = line("the thing that happened", heard=False)       # the audio never heard these words
    assert pe._mumbled(unheard, ws)
    # QfKjHJ1A4KM:8605 (2026-10-05): caption junk stacked in front of a clearly heard phrase is not mumble
    junk = [W(t=0, e=0.04, w=w, aligned=False) for w in ("I", "I'm", "didn't", "like")]
    said = [W(t=1 + i, e=1.5 + i, w=w, aligned=True) for i, w in enumerate(("explaining", "my", "situation."))]
    ws = junk + said
    real = pe._Line([pe._Token(i, w.t, w.e, w.w) for i, w in enumerate(ws)], 0, True)
    assert not pe._mumbled(real, ws)
    ws = junk + said[:2]                                                # two heard words after the junk: still mumble
    short = pe._Line([pe._Token(i, w.t, w.e, w.w) for i, w in enumerate(ws)], 0, True)
    assert pe._mumbled(short, ws)


def test_a_stretch_after_a_cut_starts_on_a_real_word():
    """bHAuH5U4NYI:8338: stretches after cuts opened on 'well' and 'and'."""
    from boydclips import payoff_editor as pe

    def line(text):
        return pe._Line([pe._Token(i, i, i + 0.2, w) for i, w in enumerate(text.split())], 0, True)
    assert pe._trim_lead(line("well no you know"), pe._CUT_LEAD).text == "no you know"
    assert pe._lead_len(line("and"), pe._CUT_LEAD) == 1          # connector-only: dropped next to a cut
    assert pe._trim_lead(line("and"), pe._CUT_LEAD).text == "and"  # never trimmed to nothing
    assert pe._trim_lead(line("well no"), None).text == "no"       # hook trim unchanged


def test_majority_fill_never_overrides_a_locked_word():
    """Of3WRJrWw0U:3461: the defendant's 'Okay.' had voice and lips on her and
    a 2-word majority fill gave it to Boyd."""
    from boydclips import diarize as d
    labels = {0: d.BOYD, 1: d.BOYD, 2: d.DEFENDANT, 3: d.BOYD, 4: d.BOYD}
    d._majority_fill(labels, [0, 1, 2, 3, 4], d.BOYD, frozenset({2}))
    assert labels[2] == d.DEFENDANT
    d._majority_fill(labels, [0, 1, 2, 3, 4], d.BOYD)
    assert labels[2] == d.BOYD


def test_a_payoff_hook_opens_the_short_once():
    """h0UH9b8ymco:6582 (Nathan 2026-09-29): open on the handcuffs order; it
    is not repeated at the end - the replay loops into it."""
    from boydclips import payoff_editor as pe

    def line(i, t):
        return pe._Line([pe._Token(i * 5 + j, t + j * 0.3, t + j * 0.3 + 0.25, w)
                         for j, w in enumerate("could you place the handcuffs".split())], 0, True)
    lines = [line(i, i * 10.0) for i in range(4)]
    lines[3].words[-1].w = "please."
    cold, story, how = pe._arrange_hook(3, {0, 1, 2, 3}, [0, 1, 2, 3], lines, None, None,
                                        lambda ks: 5.0 * len(ks))
    assert cold == [3] and 3 not in story        # opens on it, never plays it twice


def test_a_requested_hook_spans_its_lines():
    from boydclips import payoff_editor as pe

    def line(i, text):
        return pe._Line([pe._Token(i * 20 + j, i * 5.0 + j * 0.3, i * 5.0 + j * 0.3 + 0.2, w)
                         for j, w in enumerate(text.split())], 0, True)
    lines = [line(0, "to 10 years in the prison"), line(1, "Deputy Laura could you do me a favor"),
             line(2, "could you place the handcuffs on him please")]
    assert pe._requested_lines("deputy laura could you do me a favor could you place the handcuffs",
                               lines, [0, 1, 2]) == [1, 2]
    assert pe._requested_lines("something never said", lines, [0, 1, 2]) == []


def test_an_age_is_not_a_sentence_length():
    """h0UH9b8ymco:6582: '20-Year-Old' was refused as a 20-year sentence."""
    from boydclips import locked_packaging as lp
    assert lp._durations_in("Judge Boyd Calls Out 20-Year-Old Doing Nothing") == set()
    assert lp._durations_in("gets 20 years in prison") == {(20, "year")}


def test_gap_join_keeps_a_deliberately_cut_sentence_out():
    """QfKjHJ1A4KM:8182 (2026-10-05): a skipped whole sentence ("He was quite wasted.") stays cut, while a
    short acknowledgement between two kept stretches is still joined."""
    from boydclips import payoff_editor as pe

    def line(i0, t, text):
        ws = text.split()
        return pe._Line([pe._Token(i0 + j, t + 0.3 * j, t + 0.3 * j + 0.25, w) for j, w in enumerate(ws)], 0)

    def run(mid):
        lines = [line(0, 0.0, "I was walking out."), line(10, 1.4, mid), line(20, 2.6, "Did he not tell you?")]
        story, cands = {0, 2}, {0, 1, 2}
        pe._repair_stretch_edges(story, cands, lines, None, 0, lambda g: sum(lines[j].end - lines[j].start for j in g))
        return story

    assert run("He was quite wasted.") == {0, 2}
    assert run("Yes, ma'am.") == {0, 1, 2}


def test_final_cut_skips_a_breath_inside_the_last_word():
    """QfKjHJ1A4KM:8182 (2026-10-05): "Texas" ran a second past its transcript end, through a 0.25 s dip;
    the Short must end in the real pause after it, but a real pause right after the word still ends it."""
    from boydclips import payoff_editor as pe
    cfg = {**pe.BANGER_DEFAULTS, "head_pad_s": 0.05, "join_in_s": 0.11, "join_out_s": 0.14, "final_tail_s": 0.25,
           "dead_air_s": 2.5, "snap_s": 0.6}
    dip = [(9262.5, 9262.65), (9264.2, 9264.45), (9265.55, 9266.0)]
    out = pe._fit_to_audio([pe.Segment(9262.7, 9264.17)], dip, cfg)
    assert out[-1].end_s >= 9265.55
    clean = [(9262.5, 9262.65), (9264.2, 9264.8)]
    out = pe._fit_to_audio([pe.Segment(9262.7, 9264.17)], clean, cfg)
    assert out[-1].end_s <= 9264.5


def test_glide_cards_glide_in_and_slide_the_red(tmp_path):
    """Nathan 2026-10-05 picked "glide": the whole line glides in once (move + fade + grow), the red slides on and
    off each word, no per-word pop events, every card centred on the seam."""
    from boydclips import render
    style = live_caption_style()
    assert style.get("motion") == "glide" and not style.get("side_by_speaker")
    stream = [{"i": k, "t": 0.4 * k, "e": 0.4 * k + 0.3, "w": w, "speaker": s} for k, (w, s) in enumerate(
        [("Why", "boyd"), ("did", "boyd"), ("you", "boyd"), ("go?", "boyd"),
         ("Because", "defendant"), ("I", "defendant"), ("was", "defendant"), ("late.", "defendant")])]
    cards = captions.plan_captions(stream, style)["cards"]
    assert {c["side"] for c in cards} == {"center"}
    ass = tmp_path / "c.ass"
    render.build_rail_ass(cards, style, 4.0, ass)
    text = ass.read_text(encoding="utf-8")
    assert r"\move(" in text and r"\fad(" in text and r"\t(0,90,\c" in text
    assert "Dialogue: 2," not in text                     # no pop layer
    plain = dict(style, motion="")
    render.build_rail_ass(cards, plain, 4.0, ass)
    assert r"\move(" not in ass.read_text(encoding="utf-8")   # negative control: without glide, no glide


def test_a_requested_cut_point_ends_the_line_there():
    """Nathan 2026-10-05, "cuts should be surgical": `repair-short --break-at` ends a line at the word nearest
    the requested source second (the sentence list stops at "community service"), and that line counts as a
    finished thought; without the request the long line stays whole."""
    from dataclasses import dataclass
    from boydclips import payoff_editor as pe

    @dataclass
    class W:
        t: float
        w: str
        e: float

    text = "There's going to be a $500 fine, 200 hours of community service restitution, proof of employment."
    words = [W(10 + 0.3 * k, w, 10 + 0.3 * k + 0.25) for k, w in enumerate(text.split())]
    case = {"start_s": 9.0, "end_s": 20.0}
    assert len(pe._lines(case, words)) == 1
    t_service = next(w.e for w in words if w.w == "service")
    lines = pe._lines(dict(case, cut_breaks=[t_service]), words)
    assert [ln.words[-1].w for ln in lines] == ["service", "employment."]
    assert pe._ends_sentence(lines[0], words) and lines[0].forced_end


def test_the_live_line_builder_honours_requested_cut_points():
    """The banger route builds its lines with _banger_lines: a --break-at point must end a line there too."""
    from dataclasses import dataclass
    from boydclips import payoff_editor as pe

    @dataclass
    class W:
        t: float
        w: str
        e: float

    text = "There's going to be a $500 fine, 200 hours of community service restitution, proof of employment."
    words = [W(10 + 0.3 * k, w, 10 + 0.3 * k + 0.25) for k, w in enumerate(text.split())]
    case = {"start_s": 9.0, "end_s": 20.0}
    t_cut = next(w.e for w in words if w.w == "service")
    lines = pe._banger_lines(dict(case, cut_breaks=[t_cut]), words)
    ends = [ln.words[-1].w for ln in lines]
    assert "service" in ends and pe._ends_sentence(lines[ends.index("service")], words)
    assert "service" not in [ln.words[-1].w for ln in pe._banger_lines(case, words)]
