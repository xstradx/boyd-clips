"""Regression tests for the defects found in the 2026-10-07 team review of the
five delivered Shorts (out/team-2026-10-07/). Each test has a positive and a
negative control."""
from __future__ import annotations

import json

from boydclips import captions


# ------------------------------------------------------------ contraction tails ("Y 'ALL", "MA 'AM")

def _tokens(words):
    return captions.display_tokens(captions.normalize_stream(words))


def test_a_split_contraction_is_joined_to_its_word():
    # target: the aligner stored "y" + "'all"; games: "ma" + "'am."
    assert _tokens([(0.0, "y"), (0.2, "'all"), (0.4, "need")]) == ["Y'ALL", "NEED"]
    assert _tokens([(0.0, "Yes"), (0.2, "ma"), (0.4, "'am.")]) == ["YES", "MA'AM."]
    assert _tokens([(0.0, "it"), (0.2, "’s")]) == ["IT’S"]


def test_a_quote_or_a_new_speaker_is_not_glued_on():
    # negative controls: an opening quote, a different speaker, a finished sentence
    assert _tokens([(0.0, "said"), (0.2, "'hello")]) == ["SAID", "'HELLO"]
    two = [{"t": 0.0, "w": "y", "speaker": "boyd"}, {"t": 0.2, "w": "'all", "speaker": "defendant"}]
    assert _tokens(two) == ["Y", "'ALL"]
    assert _tokens([(0.0, "done."), (0.2, "'s")]) == ["DONE.", "'S"]


# ------------------------------------------------------------ like/subscribe nudge vs the defendant's reply

def test_the_nudge_never_covers_the_defendants_reply():
    from boydclips import engage
    from boydclips.render import Segment
    segs = [Segment(100.0, 140.0)]                                   # output t = source - 100
    q = {"start_s": 110, "end_s": 112, "key": True, "punch_in": False, "speaker": "boyd"}
    later = {"start_s": 126, "end_s": 127, "key": True, "punch_in": False, "speaker": "boyd"}
    # control: with only the judge talking the nudge follows her line at 12.25 s (and the later one)
    assert engage.plan([q, later], segs, 40.0, end_card_start_s=38.0) == [12.25, 27.25]
    # the defendant answers 12.5-15 s (target, 2026-10-07: covered at 19-21.5 s): the nudge moves on
    reply = {"start_s": 112.5, "end_s": 115.0, "key": False, "punch_in": False, "speaker": "defendant"}
    got = engage.plan([q, reply, later], segs, 40.0, end_card_start_s=38.0)
    assert got == [27.25]
    dur = float(engage.cfg_of(None)["duration_s"])
    assert all(not (12.5 < t + dur and t < 15.0) for t in got)


# ------------------------------------------------------------ repair --reason reaches the caption proofreader

class _RecordingAI:
    def __init__(self):
        self.users = []

    def complete(self, system, user, schema, label):
        self.users.append(user)
        return {"fixes": [], "names": [], "notes": ""}


def test_the_repair_request_reaches_the_caption_proofreader(tmp_path):
    from boydclips import caption_proof as cp
    stream = [{"i": k, "t": 1.0 + k * 0.3, "e": 1.25 + k * 0.3, "src_t": 101.0 + k * 0.3, "w": w, "speaker": "boyd"}
              for k, w in enumerate("each of the cost numbers".split())]
    ai = _RecordingAI()
    # control: no request -> no request section, one cached call
    cp.proof(stream, analyzer=ai, review_dir=tmp_path, listen=lambda a, b, p: [], case={})
    assert "REQUESTED CORRECTION" not in ai.users[-1]
    cp.proof(stream, analyzer=ai, review_dir=tmp_path, listen=lambda a, b, p: [], case={})
    assert len(ai.users) == 1
    # the repair's --reason is in the prompt, and asks again instead of reusing the unrequested answer
    _out, rep = cp.proof(stream, analyzer=ai, review_dir=tmp_path, listen=lambda a, b, p: [],
                         case={"edit_request": "Caption says 'cost numbers'; the judge said 'cause numbers'."})
    assert len(ai.users) == 2 and "REQUESTED CORRECTION" in ai.users[-1] and "cause numbers" in ai.users[-1]
    assert rep["edit_request"].startswith("Caption says")


# ------------------------------------------------------------ the last caption frozen under the end card

def _short_graph(monkeypatch, card_dir, speech_end):
    from boydclips import cta, render
    from boydclips.config import load_config
    captured = []
    monkeypatch.setattr(render, "_run", lambda cmd, cwd=None, timeout=3600: captured.append(cmd))
    monkeypatch.setattr(render, "probe_duration", lambda p: 1.0)
    cfg = dict(load_config().require("output.short"), vertical_mode="duo_fill", watermark=False)
    win = render.plan_fill_window("crop=640:360:0:0", 1080 / 960)
    ass = card_dir / "captions.ass"
    ass.write_text("[Script Info]\n", encoding="utf-8")
    card = cta.end_card_plan(cfg, 52.0, speech_end)
    render.render_short(card_dir / "src.mp4", 0.0, [render.Segment(1.0, 30.0), render.Segment(31.0, 54.0)], cfg,
                        ass, card_dir / "short.mp4", tile_crops=(win, win), duo_punch=[(win, win), (win, win)],
                        end_card=card)
    return captured[-1][captured[-1].index("-filter_complex") + 1]


def test_the_held_frame_is_cloned_before_the_captions_are_burned(monkeypatch):
    """robbery/target 2026-10-07: tpad cloned a frame that already carried the last caption, so
    "FOR ANY TIME SERVED." sat over the end card for the whole hold."""
    import shutil
    import uuid
    from pathlib import Path
    # the fonts dir is referenced relative to the caption file: keep it on the repo's drive
    work = Path(__file__).resolve().parents[1] / "out" / f"_pytest_hold_{uuid.uuid4().hex[:8]}"
    work.mkdir(parents=True)
    try:
        graph = _short_graph(monkeypatch, work, 51.6)                 # hold 1.6 s
        i_hold, i_caps = graph.index("tpad=stop_mode=clone"), graph.index("ass=captions.ass")
        i_card = graph.index("ass=short_end_card.ass")
        assert i_hold < i_caps < i_card
        graph = _short_graph(monkeypatch, work, None)                 # control: no hold, no clone
        assert "tpad=" not in graph and graph.index("ass=captions.ass") < graph.index("ass=short_end_card.ass")
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ------------------------------------------------------------ one-word cards left by a pause break

def _burrito_like(speaker_after="boyd"):
    """ "it was just the wrong" / 0.9 s pause / "timing." / Boyd answers: the burrito Short's
    "TIMING." card (2026-10-07)."""
    from boydclips import payoff_editor as editor
    from boydclips.render import Segment
    said = [(0.0, "It", "def"), (0.3, "was", "def"), (0.5, "just", "def"), (0.8, "the", "def"),
            (1.0, "wrong", "def"), (2.2, "timing.", "def"),
            (3.0, "Obviously,", speaker_after), (3.3, "you", speaker_after), (3.6, "don't", speaker_after),
            (3.9, "believe", speaker_after)]
    stream = [{"i": k, "t": t, "w": w, "speaker": s, "src_t": t} for k, (t, w, s) in enumerate(said)]
    plan = editor.ShortPlan("fx:1", "fx:1", "fx", segments=[Segment(0.0, 5.0)])
    return editor, plan, stream


def test_a_pause_break_never_strands_one_word_on_its_own_card():
    from boydclips.config import load_config
    editor, plan, stream = _burrito_like()
    sil = {"verified_audio_silences": [[1.3, 2.2]]}                 # the pause before "timing."
    hard = editor.caption_hard_breaks(plan, stream, sil)
    assert 5 not in hard                                            # the pause is read through
    style = dict(load_config().require("output.short").get("captions", {}))     # as pipeline builds cap_cfg
    style.update(dict(style.pop("rail", {}) or {}))
    style = captions.resolve_style(style)
    cards = captions.plan_captions(stream, style, sorted(hard))["cards"]
    assert all(c["end"] - c["start"] > 1 for c in cards), [c["tokens"] for c in cards]
    assert any(c["tokens"][-1] == "TIMING." and len(c["tokens"]) > 1 for c in cards)


def test_a_pause_break_with_room_on_both_sides_still_ends_the_card():
    editor, plan, stream = _burrito_like(speaker_after="def")       # no speaker change after "timing."
    # control: the pause before "timing." leaves 5 words before it and 5 after: it stays a break
    assert 5 in editor.caption_hard_breaks(plan, stream, {"verified_audio_silences": [[1.3, 2.2]]})


# ------------------------------------------------------------ the end-card whoosh through the real mix

def test_the_mixed_whoosh_lands_at_the_card_and_the_hold_is_silent(tmp_path):
    """2026-10-07 probe: every delivered Short ends in ~1.6 s below -45 dB. Measured: the whoosh is there
    (NCC 0.96-1.00 at the card's start, ~-12 dBFS), 0.21 s long; the quiet tail is the held last frame,
    padded with silence. This runs the actual end_card_audio filter through ffmpeg and checks both."""
    import subprocess

    import numpy as np
    from boydclips import cta
    from boydclips.config import load_config
    cfg = dict(load_config().require("output.short"), max_duration_s=59)
    plan = cta.end_card_plan(cfg, 8.0, speech_end_s=7.6)            # card at 7.6 s, frame held 1.6 s
    assert plan["whoosh"]["at_s"] == plan["start_s"] == 7.6 and plan["hold_s"] == 1.6
    speech = tmp_path / "speech.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=8:c=pink:a=0.05:r=48000",
                    str(speech)], check=True)
    ins, af = cta.end_card_audio(plan, 1, "0:a", "out")
    mixed = tmp_path / "mixed.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(speech), *ins, "-filter_complex", af,
                    "-map", "[out]", str(mixed)], check=True)
    yes = cta.verify_whoosh(mixed, plan)
    assert yes["audible"] and abs(yes["lag_s"]) <= 0.01 and yes["level_db"] > -20
    y = cta._pcm(mixed)
    assert abs(len(y) / 48000 - 9.6) < 0.05                          # 8 s + the 1.6 s hold
    tail = y[int(8.02 * 48000):]                                      # after the speech and the whoosh
    assert float(np.sqrt(np.mean(tail ** 2))) < 1e-4                 # the hold after the whoosh is silent
    # negative controls: the same file judged for a whoosh 1 s earlier, and the speech without the mix
    early = dict(plan, whoosh=dict(plan["whoosh"], at_s=6.6))
    assert not cta.verify_whoosh(mixed, early)["audible"]
    assert not cta.verify_whoosh(speech, dict(plan, whoosh=dict(plan["whoosh"], at_s=6.0)))["audible"]


# ------------------------------------------------------------ which end card a Short gets

def test_full_video_card_only_when_a_longform_exists():
    from boydclips import cta
    from boydclips.config import load_config
    base = load_config().require("output.short")
    before = repr(base.get("end_card"))
    full = cta.with_end_card_text(base, cta.result_has_longform({"case_key": "x", "longform": None}))
    brand = cta.with_end_card_text(base, cta.result_has_longform({"workflow": "short_only", "longform": None}))
    repaired_full = cta.result_has_longform({"workflow": "short_only", "longform": None, "related_longform": True})
    assert cta.end_card_plan(full, 30.0)["text"] == "FULL VIDEO OUT NOW"         # full run: long-form follows
    assert cta.end_card_plan(brand, 30.0)["text"] == "TEXAS TRIAL TRACKER"       # Short-only: no promise
    assert repaired_full is True                                                 # repair of a full-run Short
    assert repr(base.get("end_card")) == before                                  # the live config is untouched



# ------------------------------------------------------------ disk preflight before a Short render

def test_disk_preflight_refuses_a_nearly_full_drive(tmp_path, monkeypatch):
    import shutil
    from collections import namedtuple

    import pytest
    from boydclips import render
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage(1e12, 1e12 - 5e9, 5e9))
    assert list(render.disk_preflight([tmp_path / "review", tmp_path / "temp"], 3.0).values()) == [5.0]
    monkeypatch.setattr(shutil, "disk_usage", lambda p: usage(1e12, 1e12 - 1e8, 1e8))   # C: on 2026-10-07
    with pytest.raises(RuntimeError, match="not enough disk"):
        render.disk_preflight([tmp_path / "review" / "not-yet-made"], 3.0)


# ------------------------------------------------------------ timed words that share one start

def test_timed_words_on_one_start_keep_their_card():
    """robbery repair 2026-10-07: "i have no" (one start, rising measured ends) + "excuses" showed as
    "EXCUSES" alone. Junk stacked with no measured timing still leaves (poll-worker, 2026-10-05)."""
    from boydclips.config import load_config
    said = [{"i": 0, "t": 0.0, "e": 0.3, "w": "faces?", "speaker": "boyd"},
            {"i": 1, "t": 2.342, "e": 2.388, "w": "i", "speaker": "defendant"},
            {"i": 2, "t": 2.342, "e": 2.468, "w": "have", "speaker": "defendant"},
            {"i": 3, "t": 2.342, "e": 2.627, "w": "no", "speaker": "defendant"},
            {"i": 4, "t": 2.488, "e": 2.788, "w": "excuses", "speaker": "defendant"},
            {"i": 5, "t": 3.12, "e": 3.3, "w": "why", "speaker": "boyd"}]
    display, audit = captions.clean_disfluencies(captions.normalize_stream(said))
    assert [x["w"] for x in display] == ["faces?", "i", "have", "no", "excuses", "why"]
    assert [x["t"] for x in display[1:5]] == sorted(x["t"] for x in display[1:5])        # spread, in order
    style = dict(load_config().require("output.short").get("captions", {}))
    style.update(dict(style.pop("rail", {}) or {}))
    cards = captions.plan_captions(said, captions.resolve_style(style))["cards"]
    assert ["I", "HAVE", "NO", "EXCUSES"] in [c["tokens"] for c in cards]
    # control: the same words with no measured ends (auto-caption guesses) are still omitted as stacked
    junk = [{k: v for k, v in w.items() if k != "e"} for w in said]
    display, audit = captions.clean_disfluencies(captions.normalize_stream(junk))
    assert [x["w"] for x in display] == ["faces?", "excuses", "why"]
    assert {a["reason"] for a in audit if not a["kept"]} == {"stacked"}


def test_the_last_caption_clears_when_the_end_card_comes_in():
    cards = [{"words": [[30.0, "FOR"], [30.4, "ANY"], [30.97, "SERVED."]], "start_s": 30.0, "clear_s": 31.51},
             {"words": [[20.0, "EARLIER"]], "start_s": 20.0, "clear_s": 21.0}]
    assert captions.clear_before(cards, 31.25) == 1
    assert cards[0]["clear_s"] == 31.25 and cards[1]["clear_s"] == 21.0
    # controls: no card time, nothing changes; a word still arriving at the card keeps its own clear
    late = [{"words": [[31.22, "SERVED."]], "start_s": 31.22, "clear_s": 31.9}]
    assert captions.clear_before(late, None) == 0 and captions.clear_before(late, 31.25) == 0
    assert late[0]["clear_s"] == 31.9


# ------------------------------------------------------------ a brief quiet reply is levelled

def test_a_brief_reply_far_under_the_judge_gets_a_gain_only_lift():
    from boydclips import audio_clean
    good = {"measured": True, "presence_db": -13.4, "snr_db": 42.0, "noise_floor_dbfs": -67.8, "hum_db": 8.6,
            "rumble_db": -37.3, "pause_std_db": 5.0, "clip_frac": 0.0, "peak_dbfs": -5.0}
    metrics = {"boyd": dict(good, speech_s=25.99, lufs=-26.07),
               "defendant": dict(good, speech_s=0.45, lufs=-40.0, presence_db=-7.9, snr_db=25.4)}
    plan = audio_clean.plan_fixes(metrics)
    assert plan["defendant"]["gain_db"] == 10.0 and plan["defendant"]["chain"] == ""      # capped lift, no EQ
    assert plan["boyd"]["gain_db"] == 0.0
    # controls: a 0.2 s blip is left alone; a brief reply already near Boyd is not touched
    metrics["defendant"]["speech_s"] = 0.2
    assert "defendant" not in audio_clean.plan_fixes(metrics)
    metrics["defendant"].update(speech_s=0.45, lufs=-26.5)
    assert audio_clean.plan_fixes(metrics)["defendant"]["gain_db"] == 0.0


def test_the_second_listen_compares_a_split_contraction_as_one_word():
    from boydclips import caption_proof as cp
    assert cp.norm_tokens("thank y 'all") == cp.norm_tokens("thank y'all") == ["thank", "y'all"]
    assert cp.norm_tokens("yes ma \u2019am.") == ["yes", "ma'am"]
    assert cp.norm_tokens("he said 'hello") == ["he", "said", "hello"]          # control: a quote is not glued


def test_a_cut_lead_trim_never_leaves_a_mid_sentence_entry():
    from boydclips import payoff_editor as pe

    def line(text):
        return pe._Line([pe._Token(i, i, i + 0.2, w) for i, w in enumerate(text.split())], 0, True)
    # target repair 2026-10-07: "and so because of you" was entered as "of you"
    assert pe._trim_lead(line("And so because of you and your mother"), pe._CUT_LEAD).text == \
        "because of you and your mother"
    assert pe._trim_lead(line("well no you know"), pe._CUT_LEAD).text == "no you know"     # control


# ------------------------------------------------------------ fonts across drives

def test_fonts_dir_works_when_the_work_folder_is_on_another_drive(tmp_path):
    """games repair 2026-10-07: "path is on mount 'C:', start on mount 'D:'" from os.path.relpath."""
    import subprocess
    from pathlib import Path
    from boydclips import render
    fonts = Path(render.__file__).resolve().parents[2] / "assets" / "fonts"
    same = render.ffmpeg_fonts_dir(fonts, fonts.parent)
    assert same == "fonts"                                                    # control: same drive stays relative
    other = Path("Z:/elsewhere") if fonts.drive.upper() != "Z:" else Path("Y:/elsewhere")
    value = render.ffmpeg_fonts_dir(fonts, other)
    assert value.startswith(fonts.drive[0]) and "\\:" in value and "\\\\" not in value
    # the escaped absolute form really loads the project's font in ffmpeg (from wherever tmp_path is)
    ass = tmp_path / "t.ass"
    ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 64\nPlayResY: 64\n\n[V4+ Styles]\n"
                   "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
                   "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
                   "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                   "Style: A,Anton,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,5,0,0,0,1\n\n"
                   "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                   "Dialogue: 0,0:00:00.00,0:00:01.00,A,,0,0,0,,HI\n", encoding="utf-8")
    absolute = str(fonts.resolve()).replace("\\", "/").replace(":", "\\:")
    proc = subprocess.run(["ffmpeg", "-v", "verbose", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.2",
                           "-vf", f"ass=t.ass:fontsdir='{absolute}'", "-frames:v", "1", "-f", "null", "-"],
                          capture_output=True, text=True, errors="replace", cwd=tmp_path)
    assert proc.returncode == 0 and "Anton-Regular.ttf" in proc.stderr


# ------------------------------------------------------------ a repair never falls back to the rule cut

def test_a_repair_refuses_instead_of_shipping_the_rule_cut():
    """games repair 2026-10-07: the brain's cut failed the cut-density guard 3 times and the route
    shipped a rule cut around the stored banger, ignoring --reason and --offer."""
    import pytest
    from boydclips import payoff_editor as pe
    from test_banger_short import _dur_of, _mk_lines
    lines = _mk_lines()
    choppy = {"keep": [2, 4, 6, 8, 10, 12, 14, 16], "hook_line": 2, "reason": "y", "overrides": []}
    args = (lambda rows, err: choppy, lines, set(range(2, 20)), 2, 19, 0, None, _dur_of(lines), pe.MIN_S, pe.MAX_S)
    kept, note, _, _ = pe._brain_cut(*args)                      # control: a normal run falls back
    assert "rule cut" in note and "cuts inside 10 s" in note
    with pytest.raises(pe.ShortPlanError, match="repair refused.*cuts inside 10 s"):
        pe._brain_cut(*args, repair_request="Keep the reply, end on the sentence.")

    def broken(rows, err):
        raise RuntimeError("login expired")
    with pytest.raises(pe.ShortPlanError, match="repair refused.*unavailable"):
        pe._brain_cut(broken, *args[1:], repair_request="fix")


def test_caption_qc_fails_when_timed_spoken_words_are_dropped_as_stacked():
    def gate(audit):
        g = [x for x in captions.kinetic_qc([], [], captions.resolve_style({}), [], audit)
             if x["gate"] == "SPOKEN_WORDS_CAPTIONED"]
        return g[0]["ok"]
    note = "3 words on one instant, original: 'i have no'"
    timed = [{"i": k, "w": w, "t": 2.342, "e": e, "kept": False, "reason": "stacked", "note": note}
             for k, (w, e) in enumerate((("i", 2.388), ("have", 2.468), ("no", 2.627)))]
    assert not gate(timed)                                              # robbery: spoken, dropped -> fail
    junk = [dict(a, e=a["t"] + 0.04) for a in timed]                    # poll-worker junk: one shared end
    assert gate(junk) and gate([dict(a, e=None) for a in timed])        # controls: junk / untimed pass


def test_a_repair_request_does_not_stop_the_transcript_only_pre_plan():
    """2026-10-07 regression: the no-brain refusal fired on pipeline's early plan_short call (no brain by
    design), so every repair-short refused instantly. Only the final, brain-driven plan may refuse."""
    from boydclips import payoff_editor as pe
    from test_banger_short import banger_case
    case, words, speakers = banger_case()
    pre = pe.plan_short({**case, "edit_request": "Keep the reply."}, "fx:100", words, {}, speakers=speakers)
    assert pre.ok, pre.refusal
    assert "repair refused" not in str(pre.refusal or "")


# ------------------------------------------------------------ the brain's kept ending survives assembly

def _burrito_rows():
    """Lines shaped like the burrito repair (2026-10-07): 10-11 lie inside a reviewed omission (the garbled
    "cigar time..." / "reac" rows), and counsel's last sentence is split "...proceed with the" / "charge."."""
    from boydclips.payoff_editor import _Line, _Token
    lines = [_Line([_Token(i, i * 4.0, i * 4.0 + 3.0, f"You used a crowbar {i}.")], 0) for i in range(22)]
    lines[16] = _Line([_Token(16, 64.0, 67.0, "Yes, I spoke with the brother and he didn't want to proceed with the")], 0)
    lines[17] = _Line([_Token(17, 67.3, 67.9, "charge.")], 0)
    return lines


def _cut(choose, lines, **kw):
    from boydclips import payoff_editor as pe
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    return pe._brain_cut(choose, lines, set(range(2, 20)), 2, 19, 0, None, dur, pe.MIN_S, pe.MAX_S, **kw)


def test_reviewed_omissions_are_never_offered_and_a_miscounted_keep_is_sent_back():
    lines = _burrito_rows()
    seen, errors = [], []
    picks = iter([{"keep": list(range(4, 16)), "hook_line": 4, "reason": "counted 4-15"},       # names 10, 11
                  {"keep": list(range(4, 10)) + list(range(12, 18)), "hook_line": 4, "reason": "by n"}])

    def choose(rows, err):
        seen.append({r["n"] for r in rows})
        errors.append(err)
        return next(picks)
    kept, note, _, _ = _cut(choose, lines, cut_omit=[[40.0, 47.9]])                 # lines 10, 11 start inside
    assert not ({10, 11} & seen[0])                                                   # never offered
    assert "not offered" in errors[1] and "[10, 11]" in errors[1]                     # the miscount goes back
    assert kept == set(range(4, 10)) | set(range(12, 18)) and "brain (" in note


def test_a_split_last_sentence_keeps_the_brains_ending():
    lines = _burrito_rows()
    pick = {"keep": list(range(12, 18)), "hook_line": 12, "reason": "end on counsel's 'charge.'"}
    kept, note, _, _ = _cut(lambda rows, err: pick, lines)
    assert max(kept) == 17 and "brain (" in note                                      # ends on "charge."
    # control: a real one-word fragment after a finished sentence is still trimmed off the ending
    lines[16] = type(lines[16])([type(lines[16].words[0])(16, 64.0, 67.0, "He did not want to proceed.")], 0)
    lines[17] = type(lines[17])([type(lines[17].words[0])(17, 67.3, 67.9, "and")], 0)
    kept, note, _, _ = _cut(lambda rows, err: pick, lines)
    assert max(kept) == 16


# ------------------------------------------------------------ burrito run 3: --break-at on "the" before "charge."

_RUN3 = [(12382.26, 12382.46, 'Stop'), (12382.46, 12382.7, 'this'), (12382.7, 12383.32, 'foolishness.'),
         (12383.4, 12383.62, 'Yes,'), (12383.62, 12383.74, 'I'), (12383.74, 12384.0, 'spoke'),
         (12384.0, 12384.18, 'with'), (12384.18, 12384.32, 'the'), (12384.32, 12384.58, 'brother'),
         (12384.58, 12384.78, 'and'), (12384.78, 12384.84, 'he'), (12384.84, 12385.06, "didn't"),
         (12385.06, 12385.14, 'want'), (12385.14, 12385.24, 'to'), (12385.24, 12385.54, 'proceed'),
         (12385.54, 12385.8, 'with'), (12385.8, 12385.96, 'the'), (12385.96, 12386.66, 'charge.'),
         (12386.88, 12387.1, 'And'), (12387.1, 12387.42, 'my')]       # real words, repair_65d089da9a


def _run3_words():
    from boydclips.short_align import AWord
    return [AWord(t=t, w=w, e=e, aligned=True, measured=True) for t, e, w in _RUN3]


def test_a_break_just_short_of_the_sentence_end_snaps_to_it():
    from boydclips import payoff_editor as pe
    words = _run3_words()
    charge = [w.w for w in words].index("charge.")
    assert pe._cut_breaks({"cut_breaks": [12385.96]}, words) == {charge}       # was "the": "charge." alone
    assert pe._cut_breaks({"cut_breaks": [12386.6]}, words) == {charge}
    # control: a break well inside the sentence stays where it was asked for
    brother = [w.w for w in words].index("brother")
    assert pe._cut_breaks({"cut_breaks": [12384.5]}, words) == {brother}


def test_a_forced_break_line_still_joins_its_sentence_at_the_ending():
    """Run 3: the --break-at line "...proceed with the" (forced_end) and "charge." were both kept by the
    brain; "charge." failed the 3-word rule alone and then the forced line dangled, so the Short ended on
    "Stop this foolishness."."""
    from boydclips import payoff_editor as pe
    words = _run3_words()
    toks = [pe._Token(i, w.t, w.e, w.w) for i, w in enumerate(words)]
    lines = [pe._Line([pe._Token(100 + k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(10)]
    stop, counsel, charge = (pe._Line(toks[0:3], 0), pe._Line(toks[3:17], 0, True, True), pe._Line(toks[17:18], 0))
    # shift the real lines to sit right after the filler lines (times relative, gaps kept)
    lines += [stop, counsel, charge]
    pick = {"keep": [4, 5, 6, 7, 8, 9, 10, 11, 12], "hook_line": 4, "reason": "end on 'charge.'"}
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    kept, note, _, _ = pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 13)), 2, 12, 0, None, dur,
                                     pe.MIN_S, pe.MAX_S)
    assert max(kept) == 12 and "brain (" in note, note


def test_a_merged_contraction_never_moves_a_cut_onto_the_next_card():
    """Burrito run 3: two "y" + "'all" merges shifted the cut at 47 s one word late, so the card
    "TEXT. REGARDS" ran across it."""
    said = ["y", "'all", "are", "my", "son.", "the", "biblical", "text.", "regards", "to", "this", "case"]
    stream = [{"i": k, "t": 1.0 + 0.3 * k, "w": w, "speaker": "boyd"} for k, w in enumerate(said)]
    cut = said.index("regards")                                            # a cut before "regards"
    cards = captions.plan_captions(stream, captions.resolve_style({"forbid_single_word_cards": True}), [cut])
    assert all(not ("TEXT." in c["tokens"] and "REGARDS" in c["tokens"]) for c in cards["cards"])
    assert captions.stream_positions([cut], captions.normalize_stream(stream)) == [cut - 1]
    # control: with no merge before it, the position is unchanged
    plain = [x for x in stream if x["w"] != "'all"]
    assert captions.stream_positions([7], captions.normalize_stream(plain)) == [7]


# ------------------------------------------------------------ mother repair (repair_6fc9e493e3): real words

_MOTHER = [(7.39, 7.73, 'your', 'boyd'), (7.73, 8.05, 'mother', 'boyd'), (10.134, 10.174, 'I', 'boyd'),
           (10.134, 10.25, 'mean', 'defendant'), (10.25, 10.33, 'I', 'defendant'), (10.33, 10.45, 'could', 'defendant'),
           (10.45, 10.61, 'sit', 'defendant'), (10.61, 10.79, 'here', 'defendant'), (10.79, 10.89, 'and', 'defendant'),
           (10.89, 11.05, 'say', 'defendant'), (11.05, 11.25, 'I', 'defendant'), (11.25, 11.53, "didn't", 'defendant'),
           (11.53, 11.77, 'but', 'defendant'), (11.788, 12.17, 'I', 'defendant'), (12.21, 12.41, 'mean', 'defendant'),
           (12.41, 13.17, 'I', 'defendant'), (13.617, 13.657, 'said', 'defendant'), (13.62, 13.74, 'no', 'defendant'),
           (13.74, 14.04, 'contest', 'defendant'), (14.04, 14.38, 'so', 'defendant'), (15.34, 15.38, 'well', 'boyd')]


def _mother_stream():
    return [{"i": 15766 + k, "t": t, "e": e, "w": w, "speaker": s} for k, (t, e, w, s) in enumerate(_MOTHER)]


def _live_style():
    from boydclips.config import load_config
    style = dict(load_config().require("output.short").get("captions", {}))
    style.update(dict(style.pop("rail", {}) or {}))
    return captions.resolve_style(style)


def test_mother_i_said_no_contest_keeps_its_subject_and_the_i_goes_with_the_defendant():
    res = captions.plan_captions(_mother_stream(), _live_style(), [])
    shown = [(c["speaker"], c["tokens"]) for c in res["cards"]]
    words = [t for _s, toks in shown for t in toks]
    assert words.count("I") == 5                                       # every spoken "I" is on a card
    assert ("boyd", ["YOUR", "MOTHER"]) in shown                       # Boyd's card no longer ends on "I"
    assert all(not (s == "boyd" and "I" in toks) for s, toks in shown)
    assert not [g for g in captions.kinetic_qc(res["cards"], res["display"], _live_style(), res["hard_breaks"],
                                                res["audit"]) if not g["ok"]]


def test_restart_still_drops_a_quick_stutter_and_the_gate_catches_a_held_word():
    stream = [{"i": k, "t": 1.0 + 0.2 * k, "e": 1.15 + 0.2 * k, "w": w, "speaker": "d"}
              for k, w in enumerate("I just I don't know.".split())]
    display, audit = captions.clean_disfluencies(captions.normalize_stream(stream))
    assert [x["w"] for x in display] == ["I", "just", "don't", "know."]  # control: a real restart goes
    gate = lambda a: [g for g in captions.kinetic_qc([], [], captions.resolve_style({}), [], a)  # noqa: E731
                      if g["gate"] == "SPOKEN_WORDS_CAPTIONED"][0]["ok"]
    assert gate(audit)                                                   # a 0.15 s stutter may go
    held = [dict(a, e=a["t"] + 0.76) if a["reason"] == "restart" else a for a in audit]
    assert not gate(held)                                                # a 0.76 s word may not


def test_a_word_is_not_moved_to_the_next_speaker_without_a_pause_before_it():
    stream = _mother_stream()
    stream[2]["t"] = 8.1                                                 # "I" right after Boyd's "mother"
    out = captions.normalize_stream(stream)
    assert out[2]["speaker"] == "boyd"
    assert captions.normalize_stream(_mother_stream())[2]["speaker"] == "defendant"


def test_a_repair_never_grows_a_stretch_by_a_long_line_the_brain_left_out():
    """mother run 1: "...walk" had no sentence end, so the edge repair added the next 14 s line."""
    import pytest
    from boydclips import payoff_editor as pe
    lines = [pe._Line([pe._Token(k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(16)]
    lines[9] = pe._Line([pe._Token(9, 36.0, 39.0, "and then you went for a walk")], 0)
    lines[10] = pe._Line([pe._Token(10, 39.4, 53.4, "and the rant goes on for fourteen seconds.")], 0)
    for k in range(11, 16):
        lines[k] = pe._Line([pe._Token(k, 54.0 + (k - 11) * 4.0, 57.0 + (k - 11) * 4.0, f"Later line {k}.")], 0)
    pick = {"keep": [4, 5, 6, 7, 8, 9, 12, 13, 14], "hook_line": 4, "reason": "stop on walk, jump on"}
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    args = (lambda rows, err: pick, lines, set(range(2, 16)), 2, 15, 0, None, dur, pe.MIN_S, pe.MAX_S)
    kept, _note, _, _ = pe._brain_cut(*args)
    assert 10 in kept                                                    # control: a normal run still repairs it
    with pytest.raises(pe.ShortPlanError, match="ends mid-sentence"):
        pe._brain_cut(*args, repair_request="fix the caption")           # a repair asks instead of adding 14 s


# ------------------------------------------------------------ burrito run 4: "son." -> "sons." (real listens)

_SONS_LISTENS = json.loads('{"large-v3/exact": [[{"w": "Y", "t": 12381.64, "e": 12381.72, "p": 0.63}, {"w": "\'all", "t": 12381.72, "e": 12381.8, "p": 0.998}, {"w": "are", "t": 12381.8, "e": 12381.8, "p": 0.998}, {"w": "my", "t": 12381.8, "e": 12381.92, "p": 0.999}, {"w": "sons.", "t": 12381.92, "e": 12382.18, "p": 0.992}], [{"w": "Y", "t": 12381.64, "e": 12381.72, "p": 0.63}, {"w": "\'all", "t": 12381.72, "e": 12381.8, "p": 0.998}, {"w": "are", "t": 12381.8, "e": 12381.8, "p": 0.998}, {"w": "my", "t": 12381.8, "e": 12381.92, "p": 0.999}, {"w": "sons.", "t": 12381.92, "e": 12382.18, "p": 0.992}]], "large-v3/context": [[{"w": "\'all", "t": 12381.66, "e": 12381.76, "p": 0.995}, {"w": "are", "t": 12381.76, "e": 12381.76, "p": 0.929}, {"w": "my", "t": 12381.76, "e": 12381.92, "p": 1.0}, {"w": "sons", "t": 12381.92, "e": 12382.2, "p": 0.565}, {"w": "stop", "t": 12382.2, "e": 12382.5, "p": 0.982}, {"w": "this", "t": 12382.5, "e": 12382.7, "p": 1.0}], [{"w": "\'all", "t": 12381.66, "e": 12381.76, "p": 0.995}, {"w": "are", "t": 12381.76, "e": 12381.76, "p": 0.929}, {"w": "my", "t": 12381.76, "e": 12381.92, "p": 1.0}, {"w": "sons", "t": 12381.92, "e": 12382.18, "p": 0.565}, {"w": "stop", "t": 12382.18, "e": 12382.5, "p": 0.982}, {"w": "this", "t": 12382.5, "e": 12382.7, "p": 1.0}]], "large-v3/wide": [[{"w": "\'all", "t": 12381.66, "e": 12381.76, "p": 0.993}, {"w": "are", "t": 12381.76, "e": 12381.76, "p": 0.893}, {"w": "my", "t": 12381.76, "e": 12381.94, "p": 0.998}, {"w": "son", "t": 12381.94, "e": 12382.18, "p": 0.43}, {"w": "stop", "t": 12382.18, "e": 12382.44, "p": 0.794}, {"w": "this", "t": 12382.44, "e": 12382.7, "p": 0.999}], [{"w": "\'all", "t": 12381.62, "e": 12381.76, "p": 0.997}, {"w": "are", "t": 12381.76, "e": 12381.76, "p": 0.975}, {"w": "my", "t": 12381.76, "e": 12381.92, "p": 0.999}, {"w": "sons,", "t": 12381.92, "e": 12382.18, "p": 0.611}, {"w": "stop", "t": 12382.28, "e": 12382.48, "p": 0.999}, {"w": "this", "t": 12382.48, "e": 12382.7, "p": 1.0}]], "medium.en/context": [[{"w": "y", "t": 12381.66, "e": 12381.74, "p": 0.194}, {"w": "\'all", "t": 12381.74, "e": 12381.8, "p": 0.998}, {"w": "are", "t": 12381.8, "e": 12381.88, "p": 0.97}, {"w": "my", "t": 12381.88, "e": 12382.02, "p": 0.996}, {"w": "sons,", "t": 12382.02, "e": 12382.3, "p": 0.534}], [{"w": "\'all", "t": 12381.74, "e": 12381.8, "p": 0.996}, {"w": "are", "t": 12381.8, "e": 12381.9, "p": 0.946}, {"w": "my", "t": 12381.9, "e": 12382.02, "p": 0.996}, {"w": "sons", "t": 12382.02, "e": 12382.3, "p": 0.564}, {"w": "stop", "t": 12382.3, "e": 12382.62, "p": 0.596}]], "medium.en/wide": [[{"w": "\'all", "t": 12381.74, "e": 12381.8, "p": 0.996}, {"w": "are", "t": 12381.8, "e": 12381.88, "p": 0.945}, {"w": "my", "t": 12381.88, "e": 12382.04, "p": 0.996}, {"w": "son", "t": 12382.04, "e": 12382.3, "p": 0.706}, {"w": "stop", "t": 12382.3, "e": 12382.6, "p": 0.772}], [{"w": "\'all", "t": 12381.74, "e": 12381.8, "p": 0.996}, {"w": "are", "t": 12381.8, "e": 12381.88, "p": 0.969}, {"w": "my", "t": 12381.88, "e": 12382.04, "p": 0.998}, {"w": "sons", "t": 12382.04, "e": 12382.3, "p": 0.247}, {"w": "stop", "t": 12382.3, "e": 12382.62, "p": 0.93}]]}')


def test_a_fix_the_independent_ear_hears_as_the_original_is_not_applied():
    """repair_ae1b221053: the caption changed Boyd's "y'all are my son." to "SONS." on large-v3's narrow
    windows while medium.en's wide window heard "son" unprompted (p 0.71). The ears disagree: the source stands."""
    from boydclips import caption_proof as cp
    anchors = {"left": ["my", 12381.76], "right": ["stop", 12382.26], "n_max": 1}
    verdicts = {k: cp.judge("son.", "sons.", plain, prompted, 12381.94, 12382.16, anchors)
                for k, (plain, prompted) in _SONS_LISTENS.items()}
    assert cp.combine(verdicts)["status"] == "accepted"                     # the old rule took "sons."
    got = cp.combine(verdicts, primary="large-v3")
    assert got["status"] == "unverified" and "ears disagree" in got["by"]
    # control: without the independent ear's dissent the unprompted support still accepts the fix
    agree = {k: v for k, v in verdicts.items() if k != "medium.en/wide"}
    assert cp.combine(agree, primary="large-v3")["status"] == "accepted"


_STUTTER = [(56.31, 56.49, 'that', 'boyd'), (56.49, 56.77, 'still', 'boyd'), (56.77, 57.29, 'outstanding?', 'boyd'),
            (57.31, 58.11, 'it', 'unknown'), (58.488, 59.09, 'was', 'other'), (59.09, 59.21, 'it', 'other'),
            (59.256, 59.47, 'was', 'other'), (59.47, 59.57, 'it', 'other'), (59.57, 59.83, 'was', 'other'),
            (59.83, 59.91, 'uh', 'unknown'), (59.91, 60.27, 'rejected', 'unknown'),
            (60.788, 61.0, 'so', 'boyd'), (61.0, 61.2, 'the', 'boyd'), (61.2, 61.5, 'brother,', 'boyd')]   # run 4


def test_unknown_words_inside_a_sentence_take_its_speaker_and_leave_no_lone_card():
    stream = [{"i": k, "t": t, "e": e, "w": w, "speaker": s} for k, (t, e, w, s) in enumerate(_STUTTER)]
    out = captions.normalize_stream(stream)
    assert out[3]["speaker"] == "other"            # "it": not after "outstanding?" (a sentence end) but into "was"
    assert out[10]["speaker"] == "other"           # "rejected" continues "...it was uh"
    cards = captions.plan_captions(stream, _live_style(), [])["cards"]
    assert all(len(c["tokens"]) > 1 for c in cards), [c["tokens"] for c in cards]
    # control: an unknown word with no neighbour within 0.6 s stays unknown
    far = [dict(x) for x in stream[:4]]
    far[3].update(t=60.0, e=60.3)
    assert captions.normalize_stream(far)[3]["speaker"] == "unknown"


def test_reviewed_speaker_overrides_relabel_counsel():
    """burrito: counsel's "Yes, I spoke with the brother..." sits in the defendant's tile and moves his
    lips' region (lip_def 1.5-1.8), so no automatic rule can tell them apart; a reviewed override can."""
    import pytest
    from boydclips import diarize
    from boydclips.short_align import AWord
    words = [AWord(t=t, w=w, e=e) for t, e, w in _RUN3]
    labels = {i: "defendant" for i in range(3, 18)} | {0: "boyd", 1: "boyd", 2: "boyd"}
    changed = diarize.apply_speaker_overrides(labels, words, [[12383.4, 12386.7, "other"]])
    assert {labels[i] for i in range(3, 18)} == {"other"} and labels[2] == "boyd" and len(changed) == 15
    with pytest.raises(ValueError):
        diarize.apply_speaker_overrides(labels, words, [[12386.7, 12383.4, "counsel"]])


def test_no_card_flashes_by_in_fast_speech():
    """mother run 3 (repair_27468f55c6): "I MEAN" was on screen 0.12 s before "I COULD SIT" replaced it."""
    stream = _mother_stream()
    res = captions.plan_captions(stream, _live_style(), [])
    cards = res["cards"]
    lives = [min(c["clear_s"], cards[k + 1]["start_s"] if k + 1 < len(cards) else 1e9) - c["start_s"]
             for k, c in enumerate(cards)]
    assert min(lives) >= captions.MIN_VISIBLE_S, list(zip([c["tokens"] for c in cards], lives))
    assert ["I", "MEAN", "I", "COULD"] in [c["tokens"] for c in cards]
    gates = {g["gate"]: g["ok"] for g in captions.kinetic_qc(cards, res["display"], _live_style(), res["hard_breaks"],
                                                              res["audit"])}
    assert gates["CARD_VISIBLE"]
    # control: the gate catches a card that is replaced 0.12 s after it appears
    flash = [dict(cards[0], start_s=1.0, clear_s=2.0), dict(cards[1], start_s=1.12, clear_s=3.0)]
    bad = [g for g in captions.kinetic_qc(flash, res["display"], _live_style(), [], res["audit"])
           if g["gate"] == "CARD_VISIBLE"][0]
    assert not bad["ok"]


def test_target_break_at_lines_stay_separate_thoughts_and_the_sentence_is_kept():
    """target (repair_204aaf4093 rows 42-49): --break-at made "...do you understand" / "yes ma'am" /
    "all right I'm going to find you guilty ... time served" forced line ends. Joined back into one span that
    started "when really what...", the ending read as a question and rows 49, 48, 47 were trimmed."""
    from boydclips import payoff_editor as pe
    said = [(10976.72, 10984.3, "And so because of you and your mother, a five year old and the other children had to sit in the car", False),
            (10984.37, 10986.5, "wait for somebody to come pick them up.", False),
            (10986.57, 10989.9, "And I'm sure they were sitting in a police car behind the cage window.", False),
            (10989.93, 10992.0, "And then everybody will be acting.", False),
            (10992.11, 10996.4, "Oh, I can't believe the police officers put a five year old in the car.", False),
            (10996.54, 11003.9, "when really what they should be saying I can't believe an adult would involve a five year old do you understand", True),
            (11004.0, 11005.06, "yes ma'am", True),
            (11005.13, 11011.44, "all right I'm going to find you guilty sentence you to 18 months in the state jail facility give you credit for any time served", True)]
    lines = [pe._Line([pe._Token(k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(42)]
    for k, (a, b, text, forced) in enumerate(said):
        lines.append(pe._Line([pe._Token(42 + k, a, b, text)], 0, True, forced))
    pick = {"keep": list(range(42, 50)), "hook_line": 42, "reason": "end on the sentence"}
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    kept, note, _, _ = pe._brain_cut(lambda rows, err: pick, lines, set(range(40, 50)), 42, 49, 0, None, dur,
                                     pe.MIN_S, pe.MAX_S)
    assert max(kept) == 49 and "brain (" in note, note


def test_an_offered_line_brings_its_neighbours_past_the_brief_cap(monkeypatch):
    """games repair_7f45c22821: --offer 4018.89 kept "I'd ask the court to" but the 320-line cap dropped the
    next line ("...either deferred or regular ... appropriate"), so the brain could not keep counsel's ask."""
    from boydclips import payoff_editor as pe
    monkeypatch.setattr(pe, "MAX_BRIEF_LINES", 12)
    lines = [pe._Line([pe._Token(k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(60)]
    seen = []
    pick = {"keep": list(range(4, 12)), "hook_line": 4, "reason": "x"}
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    pe._brain_cut(lambda rows, err: seen.append({r["n"] for r in rows}) or pick, lines, set(range(2, 20)), 2, 19, 0,
                  None, dur, pe.MIN_S, pe.MAX_S, cut_offer=[50 * 4.0 + 1.0])
    assert {48, 49, 50, 51, 52} <= seen[0]                  # the offered line 50 and its neighbours
    assert 40 not in seen[0]                                 # control: a far line that nobody named stays out


_GAMES = [(3817.992, 11.04, 11.168, 'No,'), (3818.12, 11.168, 11.328, 'ma'), (3818.28, 11.328, 11.468, "'am."),
          (3818.925, 11.973, 12.013, 'I'), (3818.5, 11.973, 12.013, 'just'), (3818.62, 11.973, 12.028, 'went'),
          (3818.98, 12.028, 12.228, 'back'), (3819.18, 12.228, 12.368, 'to,'), (3819.4, 12.448, 12.548, 'I'),
          (3819.5, 12.548, 12.628, 'guess,'), (3819.74, 12.788, 13.348, 'playing'),
          (3820.3, 13.348, 13.628, 'games,')]                     # repair_7f45c22821 word_stream 35-46


def test_games_i_just_went_is_captioned_and_the_gate_sees_source_times():
    stream = [{"i": 8643 + k, "src_t": s, "t": t, "e": e, "w": w, "speaker": "defendant"}
              for k, (s, t, e, w) in enumerate(_GAMES)]
    res = captions.plan_captions(stream, _live_style(), [])
    words = [t for c in res["cards"] for t in c["tokens"]]
    assert words[:6] == ["NO,", "MA'AM.", "I", "JUST", "WENT", "BACK"]
    # the gate: the same three words dropped as "stacked" are spoken words (they had distinct source times)
    lost = [dict(a, kept=False, reason="stacked", note="g", display_index=None) if 3 <= k <= 5 else a
            for k, a in enumerate(res["audit"])]
    g = [x for x in captions.kinetic_qc([], [], _live_style(), [], lost) if x["gate"] == "SPOKEN_WORDS_CAPTIONED"][0]
    assert not g["ok"]


def test_a_line_start_snapped_past_its_next_words_keeps_reading_order():
    """games repair_7f45c22821: the line's first word "I" (3818.40) was snapped to the end of a silence that
    starts after "just went" (3818.925), so I / just / went collapsed onto one output instant."""
    from boydclips import payoff_editor as pe
    from test_banger_short import banger_case
    case, words, speakers = banger_case()
    plan = pe.plan_short(case, "fx:100", words, {}, speakers=speakers)
    first = plan.beats[2]["start_s"]
    a = next(k for k, w in enumerate(words) if abs(w.t - first) < 1e-6)
    gap = [[words[a + 2].t + 0.05, words[a + 2].t + 0.25]]          # a short silence after the third word
    cfg = {"snap_s": 1.0, "verified_audio_silences": gap}
    plan = pe.plan_short(case, "fx:100", words, cfg, speakers=speakers)
    ts = {w["i"]: w["t"] for w in plan.word_stream}
    assert a in ts and ts[a] < ts[a + 1] < ts[a + 2], [(k, ts.get(k)) for k in (a, a + 1, a + 2)]


def test_words_snapped_onto_one_silence_end_keep_distinct_times():
    """target run 2 (repair_43ea163646): "ma'am" (in a measured silence) and the next line's "all right" were
    all snapped to 11005.99, and the caption cleaner dropped the three as stacked."""
    from boydclips import payoff_editor as pe
    from test_banger_short import banger_case
    case, words, speakers = banger_case()
    plan = pe.plan_short(case, "fx:100", words, {}, speakers=speakers)
    b = next(k for k, w in enumerate(words) if abs(w.t - plan.beats[3]["start_s"]) < 1e-6)   # a line's first word
    sil = [[words[b - 1].t - 0.01, words[b].t + 0.25]]          # the previous word and this one inside one silence
    plan = pe.plan_short(case, "fx:100", words, {"verified_audio_silences": sil}, speakers=speakers)
    ts = {w["i"]: w["t"] for w in plan.word_stream}
    got = [ts[k] for k in (b - 1, b, b + 1) if k in ts]
    assert len(got) == 3 and got[0] < got[1] < got[2], got
    assert all("tx_t" in w for w in plan.word_stream)


def test_target_maam_all_right_are_captioned_and_the_last_card_ends_a_sentence():
    rows = [(11003.52, 60.917, 60.997, 'you'), (11003.6, 60.997, 61.397, 'understand'), (11004.0, 61.714, 61.777, 'yes'),
            (11004.761, 63.386, 63.426, "ma'am"), (11005.13, 63.386, 63.426, 'all'), (11005.14, 63.386, 63.497, 'right'),
            (11006.1, 63.497, 63.637, "I'm"), (11006.24, 63.637, 63.697, 'going'), (11006.3, 63.697, 63.737, 'to'),
            (11006.34, 63.737, 63.917, 'find'), (11006.6, 63.95, 64.3, 'you'), (11006.9, 64.3, 64.7, 'guilty')]
    stream = [{"i": k, "tx_t": tx, "src_t": 11005.99 if 3 <= k <= 5 else tx, "t": t, "e": e, "w": w, "speaker": "boyd"}
              for k, (tx, t, e, w) in enumerate(rows)]
    res = captions.plan_captions(stream, _live_style(), [])
    words = [t for c in res["cards"] for t in c["tokens"]]
    assert "MA'AM" in words and "ALL" in words and "RIGHT" in words
    assert words[-1] == "GUILTY."                                   # the Short's last caption ends its sentence
    lost = [dict(a, kept=False, reason="stacked", note="g", display_index=None) if 3 <= k <= 5 else a
            for k, a in enumerate(res["audit"])]
    gate = [g for g in captions.kinetic_qc([], [], _live_style(), [], lost) if g["gate"] == "SPOKEN_WORDS_CAPTIONED"][0]
    assert not gate["ok"]                                           # transcript times differ: spoken, not junk


def test_short_cards_spend_little_of_their_life_fading(tmp_path):
    """target run 2: payoff cards on fast speech sat mostly in their 120 ms fade-in / 100 ms fade-out."""
    import re as _re
    from boydclips import render
    style = _live_style()
    said = [(10.0, "you"), (10.12, "guilty"), (10.3, "sentence"), (10.45, "you"), (10.6, "to"), (10.75, "eighteen"),
            (10.95, "months.")]
    res = captions.plan_captions([{"i": k, "t": t, "w": w, "speaker": "boyd"} for k, (t, w) in enumerate(said)],
                                 style, [])
    first = res["cards"][0]
    ass = tmp_path / "x.ass"
    render.build_rail_ass(res["cards"][:1], style, 12.0, ass)
    fades = [tuple(map(int, m)) for m in _re.findall(r"\\fad\((\d+),(\d+)\)", ass.read_text(encoding="utf-8"))]
    life_ms = (min(first["clear_s"], res["cards"][1]["start_s"]) - first["start_s"]) * 1000
    assert fades
    assert sum(a + b for a, b in fades) <= 0.3 * life_ms, (fades, life_ms)


def test_other_speakers_are_captioned_grey_even_with_every_card_centred(tmp_path):
    """spec/SPEC.md section 4: anyone else is "other": grey captions on the seam. With glide every card is centred,
    so the side-based rule never fired and counsel rendered white like Boyd (burrito run 5)."""
    from boydclips import render
    style = _live_style()
    assert style.get("seam_color")
    said = [(1.0, "regards", "boyd"), (1.3, "to", "boyd"), (1.6, "this", "boyd"), (1.9, "case.", "boyd"),
            (3.4, "yes,", "other"), (3.7, "I", "other"), (4.0, "spoke", "other"), (4.3, "with", "other"),
            (4.6, "the", "other"), (4.9, "brother.", "other")]
    res = captions.plan_captions([{"i": k, "t": t, "w": w, "speaker": s} for k, (t, w, s) in enumerate(said)],
                                 style, [])
    ass = tmp_path / "x.ass"
    render.build_rail_ass(res["cards"], style, 8.0, ass)
    events = [ln for ln in ass.read_text(encoding="utf-8").splitlines() if ln.startswith("Dialogue")]
    grey = str(style["seam_color"])
    other = [e for e in events if "SPOKE" in e or "BROTHER" in e]
    boyd = [e for e in events if "REGARDS" in e]
    assert other and all(grey in e for e in other)
    assert boyd and not any(grey in e for e in boyd)              # control: Boyd's card stays white


# ------------------------------------------------------------ the stranger test of the opening line (2026-10-08)

_COLD = {"What was in that burrito?": (False, "which burrito, and who is asking whom"),
         "you throw it so hard at your brother that he can hear when the burrito hits him in the eye?":
             (True, "someone threw a burrito at their brother hard enough to hear it hit his eye"),
         "Why did he do it?": (False, "who 'he' is and what 'it' was"),
         "Why are you hitting your mom?": (True, "a person is being asked why they hit their mother")}


def _fake_cold(text):
    ok, why = _COLD[text.strip()]
    return {"pass": ok, "missing": "" if ok else why, "reason": why}


def _cold_lines(opening_a, opening_b):
    from boydclips import payoff_editor as pe
    lines = [pe._Line([pe._Token(k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(20)]
    lines[4] = pe._Line([pe._Token(4, 16.0, 19.0, opening_a)], 0)
    lines[5] = pe._Line([pe._Token(5, 20.0, 23.0, opening_b)], 0)
    return lines


def _cold_cut(lines, picks, check, **kw):
    from boydclips import payoff_editor as pe
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    errors = []

    def choose(rows, err):
        errors.append(err)
        return picks[min(len(errors) - 1, len(picks) - 1)]
    out = pe._brain_cut(choose, lines, set(range(2, 19)), 2, 18, 0, None, dur, pe.MIN_S, pe.MAX_S,
                        cold_check=check, **kw)
    return out, errors


def _pick(first):
    return {"keep": list(range(first, 14)), "hook_line": first, "reason": "x",
            "strategy": {"viewer_question": "q", "beats": [], "why_they_stay": "w",
                         "hook_alternatives": [{"line": 5, "why_not": "longer"}]}}


def test_a_meaningless_opening_is_sent_back_and_the_stranger_safe_one_ships():
    lines = _cold_lines("What was in that burrito?",
                        "you throw it so hard at your brother that he can hear when the burrito hits him in the eye?")
    (kept, note, strategy, _), errors = _cold_cut(lines, [_pick(4), _pick(5)], _fake_cold)
    assert "stranger test" in errors[1] and "[5]" in errors[1]          # the reason and its own alternatives
    assert min(kept) == 5 and strategy["opening_check"]["pass"]
    assert [c["pass"] for c in strategy["opening_check"]["tries"]] == [False, True]


def test_when_no_opening_passes_the_short_is_held():
    import pytest
    from boydclips import payoff_editor as pe
    lines = _cold_lines("Why did he do it?", "What was in that burrito?")
    with pytest.raises(pe.ShortPlanError, match="HOLD: no opening passed the stranger test"):
        _cold_cut(lines, [_pick(4), _pick(5)], _fake_cold)


def test_a_clear_opening_passes_first_time():
    lines = _cold_lines("Why are you hitting your mom?", "Why did he do it?")
    (kept, _note, strategy, _), errors = _cold_cut(lines, [_pick(4)], _fake_cold)
    assert min(kept) == 4 and strategy["opening_check"]["pass"] and errors == [""]


def test_a_cold_check_that_cannot_run_never_passes_an_opening():
    import pytest
    from boydclips import payoff_editor as pe

    def broken(text):
        raise RuntimeError("no login")
    lines = _cold_lines("Why are you hitting your mom?", "Why did he do it?")
    with pytest.raises(pe.ShortPlanError, match="HOLD"):
        _cold_cut(lines, [_pick(4)], broken)


def test_a_snap_never_carries_a_word_onto_the_next_speaker():
    """target run 3: the defendant's "ma'am" (11004.76, a quiet word read as silence) was snapped to the
    silence end 11005.99, past Boyd's "all right" (11005.13), and captioned on Boyd's card."""
    from boydclips import payoff_editor as pe
    from test_banger_short import banger_case
    case, words, speakers = banger_case()
    plan = pe.plan_short(case, "fx:100", words, {}, speakers=speakers)
    kept = {w["i"] for w in plan.word_stream}
    # the last kept word of a defendant line followed by a kept Boyd word
    k = next(i for i in sorted(kept) if i + 1 in kept and speakers.get(i) == "defendant"
             and speakers.get(i + 1) == "boyd")
    sil = [[words[k].t - 0.02, words[k + 1].t + 0.6]]          # the quiet word and Boyd's next word "in silence"
    plan = pe.plan_short(case, "fx:100", words, {"verified_audio_silences": sil}, speakers=speakers)
    ts = {w["i"]: w["src_t"] for w in plan.word_stream}
    assert ts[k] < words[k + 1].t                                # stays before Boyd's word
    # control: a silence that ends before the next speaker's word still moves the word to its end
    short = [[words[k].t - 0.02, words[k].t + 0.2]]
    plan = pe.plan_short(case, "fx:100", words, {"verified_audio_silences": short}, speakers=speakers)
    ts = {w["i"]: w["src_t"] for w in plan.word_stream}
    assert abs(ts[k] - (words[k].t + 0.2)) < 1e-6


def test_target_yes_maam_captions_with_the_defendant():
    rows = [(11003.52, 60.917, 60.997, 'you', 'boyd'), (11003.6, 60.997, 61.397, 'understand', 'boyd'),
            (11004.0, 61.714, 61.777, 'yes', 'defendant'), (11004.761, 62.16, 62.45, "ma'am", 'defendant'),
            (11005.13, 63.386, 63.426, 'all', 'boyd'), (11005.14, 63.426, 63.497, 'right', 'boyd'),
            (11006.1, 63.497, 63.637, "I'm", 'boyd'), (11006.24, 63.637, 63.697, 'going', 'boyd'),
            (11006.3, 63.697, 63.737, 'to', 'boyd'), (11006.34, 63.737, 63.917, 'find', 'boyd')]
    stream = [{"i": k, "tx_t": tx, "src_t": tx, "t": t, "e": e, "w": w, "speaker": s}
              for k, (tx, t, e, w, s) in enumerate(rows)]       # "ma'am" at its own time (the fix above)
    cards = [(c["speaker"], c["tokens"]) for c in captions.plan_captions(stream, _live_style(), [])["cards"]]
    assert ("defendant", ["YES", "MA'AM"]) in cards
    assert any(s == "boyd" and t[:2] == ["ALL", "RIGHT"] for s, t in cards)


# ------------------------------------------------------------ reviewed line start (burrito run 7, Nathan 2026-10-08)

_RUN7 = [(12282.49, 12282.67, 'then'), (12282.67, 12282.87, 'the'), (12282.87, 12283.25, 'officer'),
         (12283.25, 12283.79, 'says'), (12283.79, 12285.07, "he's"), (12285.07, 12285.31, 'there'),
         (12285.31, 12285.57, 'trying'), (12285.57, 12285.75, 'to'), (12285.75, 12285.93, 'calm'),
         (12285.93, 12286.31, 'everybody'), (12286.31, 12287.03, 'down'), (12287.03, 12287.83, 'and'),
         (12287.83, 12287.91, 'he'), (12287.91, 12288.19, 'says'), (12288.19, 12288.41, 'that'),
         (12288.41, 12288.65, 'you'), (12288.65, 12288.91, 'pick'), (12288.91, 12289.11, 'up'),
         (12289.11, 12289.25, 'a'), (12289.25, 12289.71, 'burrito'), (12289.71, 12290.29, 'and'),
         (12290.29, 12290.41, 'you'), (12290.41, 12290.67, 'throw'), (12290.67, 12290.83, 'it'),
         (12290.83, 12291.01, 'so'), (12291.01, 12291.41, 'hard'), (12291.41, 12291.65, 'at'),
         (12291.65, 12291.83, 'your'), (12291.83, 12292.13, 'brother')]       # repair_836b02f7d5


def test_a_reviewed_line_start_opens_exactly_on_its_word():
    from boydclips import payoff_editor as pe
    from boydclips.short_align import AWord
    words = [AWord(t=t, w=w, e=e, aligned=True, measured=True) for t, e, w in _RUN7]
    case = {"start_s": 12280.0, "end_s": 12300.0, "cut_breaks": [12287.6],
            "line_starts": [[12288.41, "reviewed opening: drop the officer attribution 'he says that'"]]}
    lines = pe._banger_lines(case, words)
    texts = [ln.text for ln in lines]
    start = next(ln for ln in lines if ln.words[0].w == "you" and ln.words[0].t == 12288.41)
    assert start.reviewed_start and not any("he says that" in t for t in texts)
    assert case.pop("_line_starts_applied")[0]["dropped"] == "he says that"
    # control: without the reviewed start the line still opens on "he says that"
    plain = pe._banger_lines({"start_s": 12280.0, "end_s": 12300.0, "cut_breaks": [12287.6]}, words)
    assert any(ln.text.startswith("he says that you pick up") for ln in plain)


def test_only_the_reviewed_start_is_exempt_from_the_mid_sentence_guard():
    from boydclips import payoff_editor as pe
    lines = [pe._Line([pe._Token(k, k * 4.0, k * 4.0 + 3.0, f"You used a crowbar {k}.")], 0) for k in range(20)]
    lines[5] = pe._Line([pe._Token(5, 20.0, 22.9, "and then the officer says he's there trying to calm everybody down and")],
                        0)
    lines[6] = pe._Line([pe._Token(6, 23.0, 26.0, "you pick up a burrito and you throw it so hard at your brother")], 0)
    pick = {"keep": [2, 3, 6, 7, 8, 9, 10, 11, 12, 13], "hook_line": 2, "reason": "open the stretch on 'you pick up'"}
    dur = lambda ids: sum(lines[k].end - lines[k].start for k in ids)  # noqa: E731
    run = lambda: pe._brain_cut(lambda rows, err: pick, lines, set(range(2, 19)), 2, 18, 0, None, dur,  # noqa: E731
                                pe.MIN_S, pe.MAX_S)
    kept, note, _, _ = run()
    assert 5 in kept                                  # control: an unreviewed mid-sentence start pulls its sentence back
    lines[6].reviewed_start = True
    kept, note, _, _ = run()
    assert "brain (" in note and 6 in kept and 5 not in kept          # the reviewed start is accepted as is


def test_other_speaker_cards_are_readable_light_grey_with_the_full_outline(tmp_path):
    """burrito run 7: "TO PROCEED" in #BEBEBE on the beige wall was nearly unreadable. Other-speaker cards are a
    lighter grey and keep the same dark outline and shadow as Boyd's and the defendant's cards."""
    import re as _re
    from boydclips import render
    style = _live_style()
    grey = render._ass_rgb(style["seam_color"])
    assert grey is not None and min(grey) >= 200 and grey != (255, 255, 255)   # light, still not white
    said = [(1.0, "regards", "boyd"), (1.3, "to", "boyd"), (1.6, "this", "boyd"), (1.9, "case.", "boyd"),
            (3.4, "he", "other"), (3.7, "didn't", "other"), (4.0, "want", "other"), (4.3, "to", "other"),
            (4.6, "proceed.", "other")]
    res = captions.plan_captions([{"i": k, "t": t, "w": w, "speaker": s} for k, (t, w, s) in enumerate(said)],
                                 style, [])
    ass = tmp_path / "x.ass"
    render.build_rail_ass(res["cards"], style, 8.0, ass)
    text = ass.read_text(encoding="utf-8")
    style_line = next(ln for ln in text.splitlines() if ln.startswith("Style: Rail"))
    outline, shadow = (float(x) for x in style_line.split(",")[16:18])
    assert outline >= 4 and shadow >= 1
    other = [ln for ln in text.splitlines() if ln.startswith("Dialogue") and "PROCEED" in ln]
    boyd = [ln for ln in text.splitlines() if ln.startswith("Dialogue") and "REGARDS" in ln]
    bord = lambda lines: [float(x) for ln in lines for x in _re.findall(r"\bord([\d.]+)", ln)]  # noqa: E731
    assert other and all(b >= outline for b in bord(other))             # no thinner outline on other cards
    assert bord(other) == bord(boyd) == []                              # both use the style's full outline


# ------------------------------------------------------------ reviewed word fix (robbery "EXCUSES" -> "EXCUSE")

def test_a_reviewed_word_fix_changes_the_caption_only_where_reviewed():
    stream = [{"i": 15574, "src_t": 7853.204, "tx_t": 7853.204, "t": 2.342, "e": 2.627, "w": "no", "speaker": "defendant"},
              {"i": 15575, "src_t": 7853.351, "tx_t": 7853.351, "t": 2.488, "e": 2.788, "w": "excuses",
               "speaker": "defendant"},
              {"i": 15583, "src_t": 7859.39, "tx_t": 7859.39, "t": 3.12, "e": 3.3, "w": "excuses.", "speaker": "boyd"}]
    fix = [[7853.351, "excuses", "excuse", "reviewed: four large-v3 decodes + spectrogram"]]
    out, rep = captions.apply_word_fixes(stream, fix)
    assert [x["w"] for x in out] == ["no", "excuse", "excuses."]           # only the reviewed word, at its time
    assert stream[1]["w"] == "excuses" and rep[0]["applied"]                # the input stream is untouched
    _out, miss = captions.apply_word_fixes(stream, [[7900.0, "excuses", "excuse", "wrong time"]])
    assert miss[0]["applied"] is False                                      # control: no word there, reported


# ------------------------------------------------------------ the cover uses the Short's verified tiles

def test_the_cover_uses_the_tiles_the_short_verified(tmp_path, monkeypatch):
    import json as _json

    import pytest
    from boydclips import cover_gen, render, thumbnail
    tiles = {"ok": True, "top": {"role": "defendant", "crop": "crop=620:338:644:12"},
             "bottom": {"role": "boyd", "crop": "crop=612:338:18:12"}}       # robbery repair_7ed5eb83cc
    (tmp_path / "short_render_result.json").write_text(_json.dumps({"short_editor": {"tiles": tiles}}))
    got = cover_gen.short_tiles(tmp_path)
    assert got == {"boyd": "crop=612:338:18:12", "defendant": "crop=620:338:644:12"}
    assert cover_gen.short_tiles(tmp_path / "nothing") == {}                # control: no record, no tiles

    class Reached(Exception):
        pass

    def no_detector(*a, **k):
        raise AssertionError("the two-tile detector must not choose the cover's tiles")
    seen = {}

    def choose(cands, tile):
        seen["tile"] = tile
        raise Reached
    monkeypatch.setattr(render, "detect_tile_crops", no_detector)
    monkeypatch.setattr(thumbnail, "_judge_tile_side", no_detector)
    monkeypatch.setattr(thumbnail, "_sharpest_frame", lambda *a, **k: tmp_path / "f.png")
    monkeypatch.setattr(thumbnail, "choose_frame", choose)
    with pytest.raises(Reached):
        thumbnail.prepare_packaging_frames(tmp_path / "src.mp4", 0.0, {"start_s": 10.0, "short_tiles": got},
                                           tmp_path / "out", {})
    assert seen["tile"] == "crop=612:338:18:12"                             # Boyd's verified tile
