"""Captions 2.0 (rail style "smart", Nathan 2026-10-05 picked mockup C): punch
words, loudness pops and speaker tags on top of the karaoke rail - and style
"classic" still writes the old rail byte for byte. The model is mocked."""
import copy
import json
import re
import sys
from pathlib import Path

import pytest

from boydclips import captions, render

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import check_reveal  # noqa: E402

RAIL = {
    "preset": "clean_phrase", "mode": "karaoke", "rail_x": 540, "rail_y": 960, "font": "Anton", "font_size": 82,
    "safe_width": 980, "max_lines": 1, "outline": 6, "shadow": 2, "primary_color": "&H00FFFFFF",
    "active_color": "&H000000FF", "speaker_colors": {}, "pop_ms": 110, "pop_from": 92, "pop_peak": 106,
    "pop_rise_ms": 55, "pop_fade_ms": 60, "hold_s": 1.0, "gap_ms": 60, "target_words": 3.0, "min_words": 2,
    "max_words": 4, "hard_max_words": 4, "forbid_single_word_cards": True,
    "side_by_speaker": {"defendant": "above", "boyd": "below"}, "side_gap_px": 16, "seam_color": "&H00BEBEBE",
    "reveal_lag_s": 0.04, "max_chunks": 1, "min_chunk_words": 2, "density_target": 1.5, "density_max": 2.5,
    "clean_disfluencies": True,
}

# Boyd, then the defendant, then Boyd again (a new turn 9 s later)
SPEECH = [
    ("boyd", "It appears to me you do have anger issues."),
    ("defendant", "No, I don't have anger. Like I said, I walked away twice."),
    ("boyd", "There's going to be a $500 fine, two years deferred adjudication."),
]


def _stream():
    words, t, i = [], 0.2, 0
    for spk, text in SPEECH:
        for w in text.split():
            words.append({"i": i, "t": round(t, 3), "e": round(t + 0.25, 3), "w": w, "speaker": spk,
                          "src_t": round(100.0 + t, 3)})
            t += 0.32
            i += 1
        t += 1.2
    return words


def _style(name):
    # a 12 s fixture: budget one punch per 6 s (the live config says 12 s)
    return captions.resolve_style(dict(RAIL, style=name, punch={"seconds_per_punch": 6.0}))


class FakeAnalyzer:
    """Stands in for analyze.Analyzer: one structured call, answer scripted."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def _complete(self, label, version, system, user_text, schema):
        self.calls.append({"label": label, "system": system, "user": user_text, "schema": schema})
        return copy.deepcopy(self.answer)


def _index_of(words_upper, phrase):
    toks = phrase.split()
    for k in range(len(words_upper)):
        if [captions._pnorm(w) for w in words_upper[k:k + len(toks)]] == [captions._pnorm(w) for w in toks]:
            return k
    raise AssertionError(phrase)


def _smart(tmp_path, answer=None, faces=None):
    stream = _stream()
    style = _style("smart")
    cres = captions.plan_captions(stream, style, [], None)
    toks = captions.display_tokens(cres["display"])
    if answer is None:
        answer = {"punches": [
            {"index": _index_of(toks, "ANGER ISSUES."), "words": "ANGER ISSUES.", "why": "the judge's verdict"},
            {"index": _index_of(toks, "$500 FINE,"), "words": "$500 FINE,", "why": "the fine"},
            {"index": 3, "words": "PROBATION REVOKED", "why": "invented"},          # not in the stream
            {"index": 0, "words": "IT APPEARS", "why": "weak"},                    # over the budget
        ]}
    fake = FakeAnalyzer(answer)
    out = captions.smart_pass(cres, stream, style, [], fake, tmp_path, None, faces)
    return stream, style, out, fake


def test_classic_is_a_no_op_and_writes_the_old_rail_byte_for_byte(tmp_path):
    stream = _stream()
    old_style = captions.resolve_style(dict(RAIL))                    # no style key: the pre-2.0 config
    classic = _style("classic")
    a = captions.plan_captions(stream, old_style, [], None)
    b = captions.plan_captions(stream, classic, [], None)
    fake = FakeAnalyzer({"punches": []})
    assert captions.smart_pass(b, stream, classic, [], fake, tmp_path) is b and not fake.calls
    pa, pb = tmp_path / "a.ass", tmp_path / "b.ass"
    render.build_rail_ass(a["cards"], old_style, 30.0, pa)
    render.build_rail_ass(b["cards"], classic, 30.0, pb)
    assert pa.read_bytes() == pb.read_bytes()
    assert "\\blur" not in pb.read_text(encoding="utf-8") and "JUDGE" not in pb.read_text(encoding="utf-8")


def test_punch_words_are_validated_against_the_stream(tmp_path):
    _stream_, _style_, out, fake = _smart(tmp_path)
    assert len(fake.calls) == 1 and fake.calls[0]["label"] == "caption_punch"
    kept = [p["text"] for p in out["smart"]["punch"]["kept"]]
    assert kept == ["ANGER ISSUES.", "$500 FINE,"]
    assert captions.punch_budget(out["display"], captions.smart_cfg(_style_)) == 2
    dropped = {d["words"]: d["reason"] for d in out["smart"]["punch"]["dropped"]}
    assert dropped["PROBATION REVOKED"] == "not in the word stream"
    assert dropped["IT APPEARS"].startswith(("over the budget", "within"))
    # the model saw numbered words and the budget
    assert "at most 2 picks" in fake.calls[0]["system"].lower() or "At most 2 picks" in fake.calls[0]["system"]


def test_validate_drops_names_function_words_and_over_budget():
    display = captions.normalize_stream([
        {"i": 0, "t": 0.0, "w": "You", "speaker": "boyd"}, {"i": 1, "t": 0.3, "w": "told", "speaker": "boyd"},
        {"i": 2, "t": 0.6, "w": "Jesse", "speaker": "boyd"}, {"i": 3, "t": 0.9, "w": "to", "speaker": "boyd"},
        {"i": 4, "t": 1.2, "w": "leave.", "speaker": "boyd"}, {"i": 5, "t": 20.0, "w": "Two", "speaker": "boyd"},
        {"i": 6, "t": 20.3, "w": "years.", "speaker": "boyd"}])
    toks = captions.display_tokens(display)
    cfg = captions.smart_cfg(dict(_style("smart"), punch={"seconds_per_punch": 30.0}))     # budget 1
    raw = {"punches": [{"index": 5, "words": "TWO YEARS.", "why": "sentence"},
                       {"index": 2, "words": "JESSE", "why": "a name"},
                       {"index": 3, "words": "TO", "why": "glue"},
                       {"index": 1, "words": "TOLD", "why": "over budget"}]}
    kept, dropped = captions.validate_punches(raw, display, toks, set(), cfg)
    assert [k["text"] for k in kept] == ["TWO YEARS."]
    reasons = {d["words"]: d["reason"] for d in dropped}
    assert reasons["JESSE"] == "a name" and reasons["TO"] == "no content word"
    assert reasons["TOLD"].startswith("over the budget")
    # a pick across a render join is dropped
    kept, dropped = captions.validate_punches({"punches": [{"index": 5, "words": "TWO YEARS.", "why": ""}]},
                                              display, toks, {6}, cfg)
    assert not kept and dropped[0]["reason"] == "crosses a render join"


def test_punch_phrase_is_never_split_and_every_classic_gate_holds(tmp_path):
    stream, style, out, _fake = _smart(tmp_path)
    qc = captions.kinetic_qc(out["cards"], out["display"], style, out["hard_breaks"], out["audit"])
    assert all(g["ok"] for g in qc), [g for g in qc if not g["ok"]]
    for p in out["smart"]["punch"]["kept"]:
        holders = [c for c in out["cards"] if c["start"] < p["b"] and p["a"] < c["end"]]
        assert len(holders) == 1 and holders[0]["start"] <= p["a"] and p["b"] <= holders[0]["end"]
        assert holders[0]["smart"]["punch"] is not None
    sizes = [c["end"] - c["start"] for c in out["cards"]]
    assert max(sizes) <= 4


def test_punch_line_is_bigger_and_fits(tmp_path):
    _stream_, style, out, _fake = _smart(tmp_path)
    card = next(c for c in out["cards"] if c["smart"]["punch"])
    lines = card["smart"]["lines"]
    punch = next(ln for ln in lines if ln["punch"])
    assert punch["em"] == pytest.approx(82 * 1.4, abs=1)
    assert all(ln["width"] <= 980 for ln in lines)
    # shrink-to-fit only the punch line: a very long punch word
    long_card = {"tokens": ["MISREPRESENTATIONS", "AGAIN"], "smart": {"punch": [0, 1]}}   # 857 px plain, 1196 at 1.4x
    lines = captions.smart_lines(long_card, captions.smart_cfg(style))
    assert all(ln["width"] <= 980 for ln in lines)
    assert next(ln for ln in lines if ln["punch"])["em"] < 82 * 1.4
    assert all(ln["em"] == 82 for ln in lines if not ln["punch"])


def test_smart_ass_reveals_nothing_early_and_highlights_on_the_word(tmp_path):
    stream, style, out, _fake = _smart(tmp_path)
    ass = tmp_path / "smart.ass"
    render.build_rail_ass(out["cards"], style, 40.0, ass)
    text = ass.read_text(encoding="utf-8")
    assert "\\blur" in text and "\\fs199" in text                     # glow + the 1.4x punch line (115 em)
    words = [{"s": w["t"] + 0.04, "w": captions.display_tokens([w])[0]} for w in out["display"]]
    # every state (line, glow, pop, tag) starts on a spoken word's start: the
    # classic karaoke contract - a card appears with its first word, never before
    starts = {}
    for w in words:
        starts.setdefault(check_reveal._norm(w["w"]), []).append(w["s"])
    word_starts = [w["s"] for w in words]
    for ln in text.splitlines():
        if ln.startswith("Dialogue:"):
            t = check_reveal.ass_seconds(ln.split(",")[1])
            assert any(-0.001 <= t - s <= 0.011 for s in word_starts), ln[:120]
    # every red highlight starts exactly on its word
    for tok, t in check_reveal.highlighted(str(ass), "&H000000FF"):
        n = check_reveal._norm(tok)
        assert any(abs(t - s) <= 0.011 for s in starts.get(n, [])), (tok, t)
    # no event starts before the first word of the Short
    first = min(w["s"] for w in words)
    assert all(check_reveal.ass_seconds(ln.split(",")[1]) >= first - 0.011
               for ln in text.splitlines() if ln.startswith("Dialogue:"))


def test_speaker_tag_once_per_turn_never_a_name_never_across_the_seam(tmp_path):
    _stream_, style, out, _fake = _smart(tmp_path)
    tagged = [(c["speaker"], c["smart"]["tag"]["text"]) for c in out["cards"] if c["smart"]["tag"]]
    assert tagged == [("boyd", "JUDGE"), ("defendant", "DEFENDANT"), ("boyd", "JUDGE")]
    turn_starts = [k for k, c in enumerate(out["cards"]) if k == 0 or out["cards"][k - 1]["speaker"] != c["speaker"]]
    assert [k for k, c in enumerate(out["cards"]) if c["smart"]["tag"]] == turn_starts
    for c in out["cards"]:
        geo = captions.smart_geometry(c, style)
        if geo.get("tag") and c["side"] == "below":
            assert geo["tag"]["box"][1] >= 961                    # Boyd's tag stays on her half
        if geo.get("tag") and c["side"] == "above":
            assert geo["tag"]["box"][3] <= 960
    # a back-and-forth inside repeat_after_s is not re-tagged
    style2 = dict(style, speaker_tag={"repeat_after_s": 60.0})
    stream = _stream()
    cres = captions.plan_captions(stream, style2, [], None)
    out2 = captions.smart_pass(cres, stream, style2, [], None, None)
    assert [c["smart"]["tag"]["text"] for c in out2["cards"] if c["smart"]["tag"]] == ["JUDGE", "DEFENDANT"]


def test_loudness_classes():
    display = captions.normalize_stream([
        {"i": k, "t": k * 0.3, "w": w, "speaker": "defendant"}
        for k, w in enumerate("I walked away in the room quietly now".split())])
    levels = [-20.0, -12.0, -20.0, -12.0, -20.0, -20.0, -30.0, -20.0]
    cfg = captions.smart_cfg(_style("smart"))
    cls, rel = captions.loud_classes(display, levels, cfg)
    assert cls[1] == 1                 # WALKED +8 dB: a shouted content word pops hard
    assert cls[3] == 0                 # IN +8 dB: a function word never gets the hard pop
    assert cls[6] == -1                # QUIETLY -10 dB: no pop
    assert rel[0] == 0.0


def test_loud_and_quiet_words_change_only_the_pop(tmp_path):
    stream, style, out, _fake = _smart(tmp_path)
    card = out["cards"][0]
    n = len(card["tokens"])
    card["smart"]["level"] = [1] + [-1] * (n - 1)
    card["smart"]["lines"] = captions.smart_lines(card, captions.smart_cfg(style))
    events = render.smart_card_events(card, style, 40.0, "&H00FFFFFF", "&H00FFFFFF", "&H000000FF", 0.04)
    pops = [e for e in events if e.startswith("Dialogue: 2") and "\\t(" in e]
    assert len(pops) == 1 and "\\fscx118" in pops[0]               # only the loud first word pops, harder


def test_face_check_drops_the_punch_not_the_words(tmp_path):
    stream, style, out, _fake = _smart(tmp_path)
    card = next(c for c in out["cards"] if c["smart"]["punch"] and c["side"] == "below")
    geo = captions.smart_geometry(card, style, tag=False)
    face = [{"t": card["start_s"], "slot": "bottom", "x": 300.0, "y": geo["block"][3] - 120.0, "w": 400.0, "h": 260.0}]
    stream = _stream()
    cres = captions.plan_captions(stream, style, [], None)
    out2 = captions.smart_pass(cres, stream, style, [], None, tmp_path, None, face)  # cached picks, no model
    hit = next(c for c in out2["cards"] if c["text"] == card["text"])
    assert hit["smart"]["punch"] is None and len(hit["smart"]["lines"]) == 1
    assert hit["text"] in out2["smart"]["punch_demoted_for_face"]


def test_picks_are_cached_by_word_stream(tmp_path):
    _s, style, out, fake = _smart(tmp_path)
    assert (tmp_path / "caption_punch.json").exists() and (tmp_path / "caption_smart.json").exists()
    stream = _stream()
    for w in stream:                                   # a reveal repair moves times, not words
        w["t"] += 0.01
    cres = captions.plan_captions(stream, style, [], None)
    fake2 = FakeAnalyzer({"punches": []})
    out2 = captions.smart_pass(cres, stream, style, [], fake2, tmp_path)
    assert not fake2.calls and out2["smart"]["punch"]["source"] == "cache"
    assert [p["text"] for p in out2["smart"]["punch"]["kept"]] == [p["text"] for p in out["smart"]["punch"]["kept"]]


def test_a_failed_model_call_keeps_the_classic_cards(tmp_path):
    class Broken:
        def _complete(self, *a, **k):
            raise RuntimeError("model call limit reached")
    stream = _stream()
    style = _style("smart")
    cres = captions.plan_captions(stream, style, [], None)
    texts = [c["text"] for c in cres["cards"]]
    out = captions.smart_pass(cres, stream, style, [], Broken(), tmp_path)
    assert [c["text"] for c in out["cards"]] == texts
    assert out["smart"]["punch"]["source"].startswith("model failed")
    assert not any(c["smart"]["punch"] for c in out["cards"])
    json.dumps(out["smart"], default=str)


def _loud_cards(tmp_path):
    stream, style, out, _fake = _smart(tmp_path)
    cfg = captions.smart_cfg(style)
    for c in out["cards"]:                       # every content word shouted: the hardest case for spacing
        c["smart"]["level"] = [1 if captions._is_content(t) else 0 for t in c["tokens"]]
        c["smart"]["lines"] = captions.smart_lines(c, cfg)
    return style, out["cards"]


def test_a_popped_word_never_touches_its_neighbours_measured(tmp_path):
    style, cards = _loud_cards(tmp_path)
    chk = render.pop_overlap_check(cards, style, tmp_path / "pop", only_loud=False)
    assert chk["checked"] >= 10 and chk["ok"], [r for r in chk["rows"] if not r["ok"]]
    assert all(r["clearance_px"] is not None and r["clearance_px"] > 0 for r in chk["rows"])


def test_pop_overlap_check_fails_without_the_reserved_room(tmp_path, monkeypatch):
    """Negative control: the same words with the pop room switched off collide."""
    real = captions.line_layout
    monkeypatch.setattr(captions, "line_layout", lambda toks, ems, cfg, peaks=None: real(toks, ems, cfg, None))
    style, cards = _loud_cards(tmp_path)
    chk = render.pop_overlap_check(cards, style, tmp_path / "pop", only_loud=True)
    assert chk["checked"] and not chk["ok"]


def test_one_word_before_the_punch_shares_its_size(tmp_path):
    cfg = captions.smart_cfg(_style("smart"))
    lines = captions.smart_lines({"tokens": ["I", "WALKED", "AWAY", "TWICE."], "smart": {"punch": [1, 3]}}, cfg)
    assert len(lines) == 1 and lines[0]["ems"] == [115.0, 115.0, 115.0, 82.0]
