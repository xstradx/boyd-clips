"""The worked-example library the Short editor cuts from (spec/REVERSE_EDIT.md stage 4)."""
import json

import pytest

from boydclips import edit_examples as ee


def _ex(sid, vid, words, kept_idx, title="Prison or Probation? #court", views=20000, rel=2.0,
        end_kind="sentence/consequence", **summary):
    st = [{"t": 100.0 + 2 * k, "e": 101.5 + 2 * k, "w": w, "spk": "boyd" if k % 5 else "defendant",
           "kept": k in kept_idx} for k, w in enumerate(words)]
    kept_t = [st[k]["t"] for k in sorted(kept_idx)]
    s = {"duration_s": 40.0, "n_pieces": 1, "chronological": True, "max_cuts_in_10s": 0, "end_kind": end_kind}
    s.update(summary)
    return {"id": sid, "title": title, "views": views, "views_rel_channel": rel,
            "source": {"video_id": vid, "span": [100.0, 200.0]}, "summary": s,
            "kept_intervals_src": [[kept_t[0], kept_t[-1] + 1.5]], "cut_intervals_src": [],
            "source_transcript": st}


CROWBAR = "why did you use a crowbar to break into the church for food it was closed".split()
DRUGS = "you tested positive for meth again and you told me you were clean last time".split()


@pytest.fixture
def lib(tmp_path):
    exs = [_ex("A", "v1", CROWBAR, set(range(2, 12))),
           _ex("B", "v2", DRUGS, set(range(1, 14)), rel=50.0),
           _ex("C", "v1", CROWBAR, set(range(0, 10))),                       # same stream as A
           _ex("LONG", "v3", CROWBAR, set(range(15)), duration_s=146.0),
           _ex("CHOP", "v4", CROWBAR, set(range(0, 15, 2)), max_cuts_in_10s=7, n_pieces=16),
           _ex("REORD", "v5", CROWBAR, set(range(15)), chronological=False)]
    for ex in exs:
        (tmp_path / f"{ex['id']}.json").write_text(json.dumps(ex), encoding="utf-8")
    return tmp_path


def test_load_drops_the_sloppy_edits(lib):
    assert sorted(ex["id"] for ex in ee.load(lib)) == ["A", "B", "C"]


def test_pick_is_by_similarity_one_per_stream_and_honours_holdout(lib):
    banger = {"flavour": "caught_lie", "exchange": ["Why did you use a crowbar?", "It was for food."],
              "why": "broke into a church"}
    got = [ex["id"] for ex in ee.pick(banger, ee.load(lib), n=3)]
    assert got[0] in ("A", "C") and "B" in got and len(got) == 2           # one per stream
    held = [ex["id"] for ex in ee.pick(banger, ee.load(lib), n=3, exclude=["A", "v1"])]
    assert held == ["B"]                                                    # never its own edit, nor its stream


def test_render_marks_kept_and_cut_with_lengths(lib):
    text = ee.render(ee.load(lib)[0], 1)
    assert text.startswith('EXAMPLE 1: "Prison or Probation?"')
    assert "[CUT, before]" in text and "[KEPT " in text and "[CUT, after]" in text
    assert "#court" not in text and "Boyd:" in text


def test_short_edit_references_are_optional_and_never_auto_loaded(monkeypatch):
    from boydclips.analyze import Analyzer
    sent = {}
    a = Analyzer.__new__(Analyzer)
    a.prompt_versions = {}
    a._complete = lambda label, version, system, user, schema: sent.update(json.loads(user)) or {"keep": []}
    case = {"banger": {"flavour": "caught_lie", "why": "w", "exchange": ["x"]}}
    a.short_edit(case, [{"n": 1}], examples=["EXAMPLE 1: ..."])
    assert sent["examples"] == ["EXAMPLE 1: ..."] and sent["lines"] == [{"n": 1}]
    sent.clear()
    monkeypatch.setattr(ee, "for_banger", lambda *a, **k: pytest.fail("old examples auto-loaded"))
    a.short_edit(case, [{"n": 1}])
    assert "examples" not in sent and sent["lines"] == [{"n": 1}]


def test_the_real_library_is_present_and_renders():
    lib = ee.load()
    assert len(lib) >= 20
    out = ee.for_banger({"flavour": "caught_lie", "exchange": ["why are you not reporting"], "why": "x"})
    assert len(out) == 3 and all("[KEPT " in x for x in out)
