"""A third speaker: counsel, the clerk, probation and family are "other", not
the defendant (2026-09-28, crowbar 2ke8yWbgfnk:5258: counsel's "the criminal
mission was that he used a crowbar to get into the church" was captioned and
edited as the defendant's line)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from boydclips import captions, diarize, payoff_editor as editor, render, short_tiles
from boydclips.short_align import AWord

from test_banger_short import SCRIPT, banger_case, live_caption_style

RNG = np.random.default_rng(7)
VOICE = {k: v / np.linalg.norm(v) for k, v in (("boyd", RNG.normal(size=192)), ("defendant", RNG.normal(size=192)),
                                               ("counsel", RNG.normal(size=192)))}


def _windows(who: str, n: int) -> np.ndarray:
    """n ECAPA-like windows of one voice: same-speaker cosine about 0.5, like
    the measured hearings (not the 0.99 of a clean synthetic voice)."""
    x = VOICE[who] + RNG.normal(size=(n, 192)) / np.sqrt(192)
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def _split(voices, lip_def):
    X = np.vstack([_windows(w, n) for w, n in voices])
    labels = np.array(["boyd" if w == "boyd" else "defendant" for w, n in voices for _ in range(n)], dtype=object)
    centres = np.arange(len(X)) * 0.25
    return diarize.split_third_voice(centres, X, labels, centres, np.asarray(lip_def, float))


def test_counsel_is_other_and_the_defendant_stays_the_defendant():
    # Boyd 40 | the defendant 40 (30 with his lips moving, 10 with them still) |
    # counsel 30, three of them while HIS mouth moves (a contaminated seed)
    lip = np.r_[np.zeros(40), np.full(30, 3.0), np.zeros(10), np.zeros(27), np.full(3, 3.0)]
    labels, rec = _split([("boyd", 40), ("defendant", 40), ("counsel", 30)], lip)
    assert rec["ok"], rec
    assert list(labels[:40]) == ["boyd"] * 40                                    # Boyd untouched
    assert list(labels[40:80]) == ["defendant"] * 40                             # negative control: his voice,
    assert list(labels[80:107]) == ["other"] * 27                                # lips still or not, stays his
    assert list(labels[107:]) == ["unknown"] * 3                                 # far voice + moving face: conflict


def test_no_third_voice_splits_nothing():
    # control: only the defendant talks besides Boyd, half of it with his lips still
    lip = np.r_[np.zeros(40), np.tile([3.0, 0.0], 30)]
    labels, rec = _split([("boyd", 40), ("defendant", 60)], lip)
    assert rec["ok"] and "other" not in set(labels) and list(labels[40:]) == ["defendant"] * 60


def test_without_his_lips_nothing_is_split():
    labels, rec = _split([("boyd", 20), ("defendant", 20), ("counsel", 20)], np.zeros(60))
    assert not rec["ok"] and list(labels[20:]) == ["defendant"] * 40            # the old two-way behaviour
    labels, rec = _split([("boyd", 20), ("defendant", 20), ("counsel", 20)], np.r_[np.zeros(20), np.full(5, 3.0),
                                                                                    np.zeros(35)])
    assert not rec["ok"] and "fewer than 8" in rec["why"]


def test_majority_fill_works_with_three_speakers():
    labels = {0: "other", 1: "other", 2: "defendant", 3: "other", 4: "unknown", 5: "other"}
    assert diarize._majority_fill(labels, list(labels), "other") == 2          # one-word smear + unknown
    assert set(labels.values()) == {"other"}
    labels = {0: "other", 1: "other", 2: "defendant", 3: "defendant", 4: "defendant", 5: "other"}
    diarize._majority_fill(labels, list(labels), "other")
    assert [labels[i] for i in (2, 3, 4)] == ["defendant"] * 3                  # a real run of his is kept


# ------------------------------------------------ end to end on the crowbar exchange

CROWBAR = [
    ("boyd", "or did he break in the church allegedly?"),
    ("counsel", "Well, the criminal mission was that he used a crowbar to get into the church in this particular instance."),
    ("boyd", "So why do you continue to do this?"),
    ("defendant", ">> Well, I just went over to get something to eat, they have a food pantry at the church."),
]


def _tokens(text):
    return [t.replace(">>_", ">> ") for t in text.replace(">> ", ">>_").split()]    # ">> Well," is one word


def test_attribute_words_puts_counsels_crowbar_line_on_other(monkeypatch):
    words, spans, cen, X, who_at = [], [], [], [], []
    t = 100.0
    for who, text in CROWBAR:
        t0 = t
        for tok in _tokens(text):
            words.append(AWord(round(t, 3), tok, round(t + 0.3, 3), sent_end=tok.endswith((".", "?"))))
            t += 0.34
        spans.append((who, t0, t))
        k = np.arange(t0 + 0.2, t - 0.1, 0.25)
        cen += list(k)
        X.append(_windows(who, len(k)))
        t += 0.8
    X = np.vstack(X)
    region = (99.0, t + 1.0)
    lt = np.arange(region[0], region[1], 0.1)

    def talking(role):
        return np.array([5.0 if any(w == role and a <= x <= b for w, a, b in spans) else 0.1 for x in lt])

    boyd_face, def_face = (900, 300, 110, 150), (60, 220, 70, 95)
    monkeypatch.setattr(diarize, "_ecapa_windows", lambda *a, **k: (np.array(cen), X))
    monkeypatch.setattr(diarize, "load_voice_reference", lambda *a, **k: VOICE["boyd"])
    monkeypatch.setattr(diarize, "face_motion",
                        lambda src, off, reg, face, hz=10.0: (lt, talking("boyd" if face == boyd_face else "defendant")))
    att = diarize.attribute_words(Path("x.mp4"), 0.0, words, range(len(words)), region, boyd_face, def_face)
    assert att.record["diarization"]["third_voice"]["ok"], att.record
    by_line, i = [], 0
    for who, text in CROWBAR:
        n = len(_tokens(text))
        got = [att.labels[j] for j in range(i, i + n)]
        by_line.append(max(set(got), key=got.count))
        i += n
        if who == "counsel":
            assert got == ["other"] * n, got                                      # every word, the first too
    assert by_line == ["boyd", "other", "boyd", "defendant"]                     # positive AND negative control


# ------------------------------------------------ downstream: the editor and the captions

def test_the_editor_never_takes_counsels_line_as_the_excuse():
    lines = list(SCRIPT)
    # counsel speaks between Boyd's press and the defendant's first answer
    lines.insert(2, ("other", "Judge, he has been working and the state would note he reported twice."))
    case, words, speakers = banger_case(lines=lines, first=5, last=10)
    rows_seen = []

    def choose(rows, err):
        rows_seen.extend(rows)
        raise RuntimeError("rule cut, please")
    plan = editor.plan_short(case, "fx:100", words, {}, speakers=speakers, choose=choose)
    assert plan.ok, plan.refusal
    assert plan.beats[0]["speaker"] == "boyd"                                     # Boyd-first still holds
    assert any(r["speaker"] == "other" and r["text"].startswith("Judge, he has") for r in rows_seen)
    assert not any(b["speaker"] == "other" and b["key"] for b in plan.beats)
    keyed = [b for b in plan.beats if b["key"] and b["punch_speaker"] == "defendant"]
    assert all(b["speaker"] == "defendant" for b in keyed)
    assert "Speaker \"other\" is" in editor.EDIT_PROMPT


def test_other_cards_sit_on_the_seam_never_on_a_persons_half():
    # crowbar 7.1-13.6 s: counsel's "WELL, THE CRIMINAL MISSION ... A CROWBAR"
    # on the defendant's half read as the defendant's own line
    style = dict(live_caption_style(), side_by_speaker={"defendant": "above", "boyd": "below"})   # the sided rail (glide centres everything since 2026-10-05)
    assert captions.caption_side("other", style) == "center"
    assert captions.caption_side("other", dict(style, side_by_speaker={"other": "above"})) == "center"
    assert captions.caption_side("defendant", style) == "above"                   # positive controls
    assert captions.caption_side("boyd", style) == "below"


def test_other_speaker_on_a_half_fails_the_side_rule():
    assert render._side_allowed("other", "center")
    assert render._side_allowed("defendant", "above") and render._side_allowed("boyd", "below")
    assert not render._side_allowed("other", "above")                              # negative controls
    assert not render._side_allowed("other", "below")


def test_seam_cards_are_drawn_neutral_grey(tmp_path):
    style = dict(live_caption_style(), seam_color="&H00BEBEBE")
    cards = [{"tokens": ["WELL,", "THE", "CRIMINAL"], "words": [[0.0], [0.3], [0.6]], "clear_s": 1.2,
              "side": "center", "speaker": "other", "x_left": 200, "events": []},
             {"tokens": ["I", "DID"], "words": [[1.3], [1.6]], "clear_s": 2.2,
              "side": "above", "speaker": "defendant", "x_left": 300, "events": []}]
    style["mode"] = "karaoke"
    ass = render.build_rail_ass(cards, style, 3.0, tmp_path / "c.ass").read_text(encoding="utf-8")
    lines = [ln for ln in ass.splitlines() if ln.startswith("Dialogue")]
    seam = [ln for ln in lines if "\\an4" in ln]
    sided = [ln for ln in lines if "\\an1" in ln]
    assert seam and all("{\\c&H00BEBEBE}" in ln for ln in seam)
    assert sided and not any("BEBEBE" in ln for ln in sided)
    assert render._ass_rgb("&H00BEBEBE") == (190, 190, 190) and render._ass_rgb("") is None


def test_side_gate_samples_every_side_even_when_the_spread_misses_it():
    # 2ke8yWbgfnk:5258: 14 evenly spread picks held no seam card, so the
    # lawyer's lines were never measured on the render.
    cards = [{"side": "below"}] * 30
    cards[7] = {"side": "center"}
    picks = [(k, float(k)) for k in range(len(cards))]
    sampled = render.side_sample(picks, cards, 5)
    assert (7, 7.0) in sampled and len(sampled) == 6                               # positive: seam card added
    only_boyd = [{"side": "below"}] * 30
    assert render.side_sample(picks, only_boyd, 5) == [(0, 0.0), (6, 6.0), (12, 12.0), (18, 18.0), (24, 24.0)]
    assert render.side_sample(picks[:4], cards, 5) == picks[:4]                    # controls: nothing added


class _TwoPeopleInTheCourtroom:
    COSINE_SAME = 0.363

    def load_reference(self):
        return np.ones((1, 4))

    def faces_in(self, frame, score=0.6):
        # crowbar: the defendant at the lectern left, counsel standing right, Boyd on her tile
        return [[60.0, 220.0, 70.0, 95.0, 0.9], [425.0, 205.0, 70.0, 95.0, 0.9], [990.0, 320.0, 110.0, 150.0, 0.9]]

    def embed(self, frame, row):
        return np.array([row[0], 0, 0, 0])

    def score_against(self, vec, ref):
        return 0.7 if vec[0] >= 640 else 0.1


def test_the_defendants_face_is_one_person_not_the_median_of_the_room(monkeypatch):
    court, boyd = short_tiles.Tile(0, 180, 640, 360), short_tiles.Tile(640, 180, 640, 360)
    monkeypatch.setattr(short_tiles, "_identity", lambda: _TwoPeopleInTheCourtroom())
    monkeypatch.setattr(short_tiles, "grab_frames",
                        lambda src, times: [(t, np.zeros((720, 1280, 3), np.uint8)) for t in times])
    monkeypatch.setattr(short_tiles, "measure_tiles", lambda src, grays: ([court, boyd], "grid", []))
    monkeypatch.setattr(short_tiles.render, "probe_dimensions", lambda p: (1280, 720))
    monkeypatch.setattr(short_tiles, "_label_text", lambda frame, tile: "")
    res = short_tiles.identify(Path("x.mp4"), 0.0, [1, 2, 3, 4, 5, 6])
    assert res.ok, res.refusal
    assert res.defendant_face == (60.0, 220.0, 70.0, 95.0)                      # him, not x=242 between them
