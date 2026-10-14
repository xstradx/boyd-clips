"""SAFETY_RULES R3 in the house long-form (2026-10-12): the scorer's mute spans are silenced in the body audio and no
caption or page word is shown from inside them. Before this the house route applied none, and the games long-form
(ycXsNBnijBg:2330) said a juvenile co-defendant's name aloud.

The helpers (src/boydclips/house.py) and the planner's caption mirror run on small synthetic data. The last two tests
run the renderer's captions stage on a copy of the games plan (read from the house folder, never written; skipped
when that folder is absent): a name planted inside a mute span is captioned without the mute and gone with it. The
audio itself is measured on a real finish render, not here (a render takes minutes)."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from boydclips.house import in_mute, mute_spans_for_edit, scored_mute_spans  # noqa: E402
import house_plan as hp  # noqa: E402
from test_house_plan import SPEAKERS, WORDS, base_plan, mk  # noqa: E402


def _scored(tmp_path, cases, vid="vid00000001"):
    d = tmp_path / vid
    d.mkdir(parents=True)
    (d / "scored.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    return tmp_path


# ------------------------------------------------------------------ the scorer's spans

def test_scored_spans_come_from_every_case_of_the_stream(tmp_path):
    work = _scored(tmp_path, [{"start_s": 0, "safety": {"mute_spans": [[50.0, 51.0], [10.0, 11.5]]}},
                              {"start_s": 100, "safety": {"mute_spans": [[120.0, 120.0], [10.0, 11.5]]}},
                              {"start_s": 200, "safety": {}}, {"start_s": 300}])
    assert scored_mute_spans("vid00000001:100", work) == [(10.0, 11.5), (50.0, 51.0), (120.0, 120.0)]


def test_scored_spans_refuse_a_missing_file_or_a_bad_pair(tmp_path):
    with pytest.raises(FileNotFoundError):
        scored_mute_spans("nosuchvid00:1", tmp_path)
    with pytest.raises(ValueError):
        scored_mute_spans("", tmp_path)
    bad = _scored(tmp_path / "a", [{"safety": {"mute_spans": [[5.0, 4.0]]}}])
    with pytest.raises(ValueError, match="ends before"):
        scored_mute_spans("vid00000001:1", bad)
    odd = _scored(tmp_path / "b", [{"safety": {"mute_spans": [[5.0, 6.0, 7.0]]}}])
    with pytest.raises(ValueError, match="pair"):
        scored_mute_spans("vid00000001:1", odd)


# ------------------------------------------------------------------ which seconds are silenced

W = [{"t": 10.3, "e": 10.8, "w": "Damien"}, {"t": 12.0, "e": 15.0, "w": "what?"}, {"t": 20.0, "e": 20.25, "w": "Chris"},
     {"t": 30.0, "e": 30.4, "w": "[music]"}, {"t": 40.0, "e": 40.3, "w": "Main"}, {"t": 40.35, "e": 40.6, "w": "Street"}]


def test_a_span_takes_in_the_whole_word_it_cuts_into():
    assert mute_spans_for_edit([(10.0, 10.5)], W, (0, 100)) == [(10.0, 10.8)]       # the name ran past the span
    assert mute_spans_for_edit([(11.9, 12.5)], W, (0, 100)) == [(11.9, 13.5)]       # a long word: at most 1 s more
    assert mute_spans_for_edit([(20.1, 20.1)], W, (0, 100)) == [(20.0, 20.25)]      # a zero-length pair: its word
    assert mute_spans_for_edit([(29.9, 30.1)], W, (0, 100)) == [(29.9, 30.1)]       # a [tag] is not a word
    assert mute_spans_for_edit([(40.1, 40.2), (40.25, 40.5)], W, (0, 100)) == [(40.0, 40.6)]  # merged


def test_only_spans_that_play_are_kept():
    spans = [(10.0, 10.5), (40.1, 40.2), (95.0, 96.0)]
    assert mute_spans_for_edit(spans, W, (12.0, 90.0)) == [(40.0, 40.3)]          # outside the edit: dropped
    assert mute_spans_for_edit(spans, W, (0, 100), cuts=[[39.0, 41.0, "x"]]) == [(10.0, 10.8), (95.0, 96.0)]
    # the cold_open_omit span is a cut whose words play in the cold open: its spans stay
    assert mute_spans_for_edit(spans, W, (0, 100), cuts=[[39.0, 41.0, "x"]], omit=[39.0, 41.0]) == \
        [(10.0, 10.8), (40.0, 40.3), (95.0, 96.0)]


def test_in_mute_is_any_overlap():
    assert in_mute({"t": 10.4, "e": 10.6}, [(10.5, 11.0)]) and in_mute({"t": 10.9, "e": 11.2}, [(10.5, 11.0)])
    assert not in_mute({"t": 11.0, "e": 11.2}, [(10.5, 11.0)]) and not in_mute({"t": 10.2, "e": 10.5}, [(10.5, 11.0)])


# ------------------------------------------------------------------ the planner's caption mirror

def test_mirror_drops_muted_words_and_keeps_the_timeline():
    plan = base_plan()
    plain = hp.caption_model(plan, WORDS, SPEAKERS, mutes=[])
    assert any("Marcus Delgado" in ln["text"] for ln in plain["lines"])            # control: the name is captioned
    muted = hp.caption_model(plan, WORDS, SPEAKERS, mutes=[(170.0, 170.55)])      # "Marcus Delgado" (170.0-170.55)
    text = " ".join(ln["text"] for ln in muted["lines"])
    assert "Marcus" not in text and "Delgado" not in text and "Was the passenger." in text
    assert muted["segs"] == plain["segs"] and muted["dur"] == plain["dur"]        # silenced, never cut
    for ln in muted["lines"]:                                                      # no line runs across or into it
        assert ln["b"] <= 170.0 or ln["a"] >= 170.55
    assert not any(in_mute(x, [(170.0, 170.55)]) for x in muted["words"])


def test_mirror_without_spans_is_unchanged():
    plan = base_plan(names_masked={"Marcus": "[passenger]", "Delgado": ""})
    a = hp.caption_model(plan, WORDS, SPEAKERS)          # case TEST:1 has no scored.json: no spans
    b = hp.caption_model(plan, WORDS, SPEAKERS, mutes=[])
    assert [(ln["a"], ln["b"], ln["text"]) for ln in a["lines"]] == [(ln["a"], ln["b"], ln["text"]) for ln in b["lines"]]
    assert a["mutes"] == []
    # the callers drop the muted words first; split_sentences then breaks where they were, even across a short gap
    mutes = [(120.3, 121.45)]                                  # "a conversation starts with"
    kept = [x for x in mk(120.0, "So a conversation starts with Chris. Chris says what?") if not in_mute(x, mutes)]
    assert [" ".join(x["w"] for x in s) for s in hp.split_sentences(kept)] == ["So Chris.", "Chris says what?"]
    assert [" ".join(x["w"] for x in s) for s in hp.split_sentences(kept, mutes=mutes)] ==         ["So", "Chris.", "Chris says what?"]


# ------------------------------------------------------------------ the renderer's captions, real plan

GAMES = ROOT / "out" / "review" / "2025-07-14_ycXsNBnijBg_2330_house"
NEED = ["EDIT_PLAN.json", "PREP.json", "words_large.json", "track.npz"]
real_plan = pytest.mark.skipif(not all((GAMES / n).exists() for n in NEED), reason="games house folder not on disk")


def _captions(tmp, name, plan, mutes_off=False):
    d = tmp / name
    d.mkdir()
    for n in NEED[1:]:
        shutil.copy2(GAMES / n, d / n)
    (d / "EDIT_PLAN.json").write_text(json.dumps(plan), encoding="utf-8")
    # run via -c: conftest refuses a direct house_longform.py launch; the captions stage renders nothing.
    # mutes_off replaces only the scorer's spans (the control), never the renderer
    off = ("import boydclips.house as h; h.scored_mute_spans = lambda case, work=None: []; " if mutes_off else "")
    code = (f"import runpy,sys; sys.path.insert(0, {str(ROOT / 'src')!r}); {off}"
            "sys.argv=['house_longform.py','captions','--plan',sys.argv[1]]; "
            f"runpy.run_path({str(ROOT / 'tools' / 'house_longform.py')!r}, run_name='__main__')")
    r = subprocess.run([sys.executable, "-c", code, str(d / "EDIT_PLAN.json")], cwd=str(ROOT), capture_output=True,
                       text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-800:]
    m = re.search(r"no caption inside body \(s\) (\[.*\])", r.stdout)
    spans = json.loads(m.group(1)) if m else []
    lines = []
    for ln in (d / "body.ass").read_text(encoding="utf-8").splitlines():
        if ln.startswith("Dialogue:"):
            f = ln[len("Dialogue:"):].split(",", 9)
            hms = [[float(v) for v in x.strip().split(":")] for x in f[1:3]]
            lines.append((hms[0][0] * 3600 + hms[0][1] * 60 + hms[0][2], hms[1][0] * 3600 + hms[1][1] * 60 + hms[1][2],
                          f[9]))
    return spans, lines


@real_plan
def test_games_captions_are_blank_over_every_mute(tmp_path):
    plan = json.loads((GAMES / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    spans, lines = _captions(tmp_path, "real", plan)
    assert len(spans) >= 3                                       # the three spans with the juvenile's name
    for a, b, txt in lines:
        assert not any(a < mb - 0.01 and b > ma + 0.01 for ma, mb in spans), (a, b, txt)


@real_plan
def test_a_name_planted_inside_a_mute_span_is_not_captioned(tmp_path):
    plan = json.loads((GAMES / "EDIT_PLAN.json").read_text(encoding="utf-8"))
    plan["caption_fixes"] = plan.get("caption_fixes", []) + [[3592.0, 3593.0, "Zebulon"]]   # inside 3591.7-3593.3
    _, without = _captions(tmp_path, "control", plan, mutes_off=True)
    assert any("Zebulon" in t for _, _, t in without)            # control: without the mute it is captioned
    _, muted = _captions(tmp_path, "muted", plan)
    assert not any("Zebulon" in t for _, _, t in muted)
