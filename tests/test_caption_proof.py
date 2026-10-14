"""caption_proof: name mask, AI proofread checked by a second listen, profanity, hard block.

The AI and whisper are mocked: a fake analyzer returns the proofread, a fake ear returns what "the audio"
says for a source span.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from boydclips import caption_proof as cp
from boydclips.config import load_config

SHIFT = 100.0          # output t = src_t - SHIFT (one segment)


def mk(text: str, speaker: str = "boyd", t0: float = 1.0, step: float = 0.3, i0: int = 0) -> list[dict]:
    out = []
    for k, w in enumerate(text.split()):
        st = round(t0 + k * step, 3)
        out.append({"i": i0 + k, "t": st, "e": round(st + step * 0.9, 3), "src_t": round(st + SHIFT, 3),
                    "w": w, "speaker": speaker})
    return out


class FakeAI:
    def __init__(self, answer=None, error=None):
        self.answer = answer or {"fixes": [], "names": [], "notes": ""}
        self.error = error
        self.calls = 0

    def complete(self, system, user, schema, label):
        self.calls += 1
        if self.error:
            raise RuntimeError(self.error)
        return self.answer


class FakeEar:
    """The audio of the stream: `truth` maps a stream word index to what was really said there (default:
    the stream word). Prompted decodes hear the same as unprompted ones unless `parrot` is set."""

    def __init__(self, stream, truth=None, p=0.9, parrot=False):
        self.rows = []
        truth = truth or {}
        for k, x in enumerate(stream):
            said = truth.get(k, x["w"])
            ws = said.split()
            for q, w in enumerate(ws):
                d = (x["e"] - x["t"]) / max(1, len(ws))
                st = x["src_t"] + q * d
                self.rows.append({"w": w, "t": round(st, 3), "e": round(st + d, 3), "p": p})
        self.parrot = parrot
        self.calls = 0

    def __call__(self, a, b, prompt):
        self.calls += 1
        rows = [r for r in self.rows if a <= r["t"] <= b]
        if prompt and self.parrot:
            return [{"w": w, "t": a + 0.1 * q, "e": a + 0.1 * q + 0.1, "p": 0.95} for q, w in enumerate(prompt.split())]
        return rows


def text(stream):
    return " ".join(x["w"] for x in stream)


def run(stream, ai=None, ear=None, tmp_path=None, **kw):
    return cp.proof(stream, analyzer=ai or FakeAI(), review_dir=tmp_path, listen=ear, given=set(kw.pop("given", ())),
                    **kw)


# ------------------------------------------------------------------ names


def test_defendant_name_masked_as_one_placeholder(tmp_path):
    st = mk("And this is what it says. I, Jesse Lutzenberger, do hereby judicially confess.")
    out, rep = run(st, case={"defendant_name": "Jesse Lutzenberger"}, tmp_path=tmp_path)
    assert rep["ok"], rep["hold"]
    assert "I, (his name), do hereby" in text(out)
    assert "Jesse" not in text(out) and "Lutzenberger" not in text(out)
    assert rep["masks"][0]["said"] == "Jesse Lutzenberger,"
    # the placeholder spans the whole spoken name
    ph = next(x for x in out if x["w"].startswith("(his name)"))
    assert ph["t"] == st[7]["t"] and ph["e"] == st[8]["e"]


def test_judge_boyd_name_stays(tmp_path):
    st = mk("Judge Stephanie Boyd presiding today.")
    out, rep = run(st, tmp_path=tmp_path)
    assert rep["ok"] and text(out) == text(st)


def test_given_name_list_masks_without_case(tmp_path):
    st = mk("I told Jesse to leave.")
    out, rep = run(st, tmp_path=tmp_path, given={"Jesse"})
    assert rep["ok"] and "Jesse" not in text(out) and "(name)" in text(out)


def test_unknown_full_name_blocks(tmp_path):
    st = mk("I didn't know and Dwight Kowalczyk didn't know.")
    out, rep = run(st, tmp_path=tmp_path)
    assert not rep["ok"]
    assert "a name would show" in rep["hold"] and "Dwight" in rep["hold"]


def test_places_and_dates_are_not_names(tmp_path):
    st = mk("in Bexar County, Texas, on or about the 24th of October 2024, and in South Carolina, I think.")
    out, rep = run(st, tmp_path=tmp_path)
    assert rep["ok"], rep["hold"]
    assert text(out) == text(st)


def test_businesses_are_not_names(tmp_path):
    # tLU1eJWHqs8:6000 (2026-10-08) was held for "Pizza Hut" read as a person's full name
    st = mk("You used a stolen card at Pizza Hut and then at T-Mobile, and no Domino's either.")
    out, rep = run(st, tmp_path=tmp_path)
    assert rep["ok"], rep["hold"]
    assert text(out) == text(st)
    st = mk("You used a stolen card and Dwight Kowalczyk paid at Pizza Hut.")   # negative: a person still blocks
    out, rep = run(st, tmp_path=tmp_path)
    assert not rep["ok"] and "Dwight" in rep["hold"] and "Pizza" not in rep["hold"]


def test_proofreader_names_are_masked(tmp_path):
    st = mk("My neighbor Kowalczyk hit me first.")
    ai = FakeAI({"fixes": [], "names": [{"start": 2, "end": 2, "replacement": "[his neighbor]", "who": "neighbor"}],
                 "notes": ""})
    out, rep = run(st, ai=ai, tmp_path=tmp_path)
    assert rep["ok"], rep["hold"]
    assert "Kowalczyk" not in text(out) and "(his neighbor)" in text(out)


def test_a_name_inside_a_fix_is_masked(tmp_path):
    st = mk("Mr. Smith said he was fine.", t0=1.0)
    ai = FakeAI({"fixes": [{"start": 2, "end": 5, "text": "said Jesse was fine.", "kind": "misheard",
                            "must_fix": False, "reason": "x"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st, truth={3: "Jesse"}), case={"defendant_name": "Jesse Doe"},
                   tmp_path=tmp_path)
    assert "Jesse" not in text(out)


# ------------------------------------------------------------------ fixes and the second listen


def test_dropped_word_fix_accepted_when_the_audio_has_it(tmp_path):
    st = mk("Well, this Texas.")
    ai = FakeAI({"fixes": [{"start": 1, "end": 2, "text": "this is Texas.", "kind": "missing_word",
                            "must_fix": True, "reason": "dropped is"}], "names": [], "notes": ""})
    ear = FakeEar(st, truth={1: "this is"})
    out, rep = run(st, ai=ai, ear=ear, tmp_path=tmp_path)
    assert rep["ok"], rep["hold"]
    assert text(out) == "Well, this is Texas."
    assert [r["verdict"]["status"] for r in rep["fixes_accepted"]] == ["accepted"]
    # timings: inside the original span, never before it, in order
    span0, span1 = st[1]["t"], st[2]["e"]
    fixed = out[1:]
    assert all(span0 <= x["t"] <= span1 and x["e"] <= span1 + 1e-9 for x in fixed)
    assert [x["t"] for x in fixed] == sorted(x["t"] for x in fixed)
    assert fixed[-1]["t"] == st[2]["t"]                    # "Texas." keeps its measured start


def test_same_length_fix_keeps_every_word_time(tmp_path):
    st = mk("No, I don't have anger. Like I said")
    ai = FakeAI({"fixes": [{"start": 4, "end": 4, "text": "any.", "kind": "misheard", "must_fix": False,
                            "reason": "x"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st, truth={4: "any."}), tmp_path=tmp_path)
    assert rep["ok"]
    assert out[4]["w"] == "any." and (out[4]["t"], out[4]["e"]) == (st[4]["t"], st[4]["e"])


def test_fabricated_fix_rejected_by_the_second_listen(tmp_path):
    st = mk("I'll tell you, I didn't know and other people didn't know.", speaker="defendant")
    ai = FakeAI({"fixes": [{"start": 0, "end": 10, "text": "He said he was guilty.", "kind": "misheard",
                            "must_fix": True, "reason": "fabricated"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st), tmp_path=tmp_path)
    assert text(out) == text(st)
    assert len(rep["fixes_rejected"]) == 1 and not rep["fixes_accepted"]
    assert rep["ok"]                    # a rejected fix is not a hold: the audio confirmed the caption


def test_parroted_prompt_does_not_beat_a_confident_plain_decode(tmp_path):
    st = mk("I'll tell you, I didn't know and other people didn't know.", speaker="defendant")
    ai = FakeAI({"fixes": [{"start": 0, "end": 10, "text": "He said he was guilty.", "kind": "misheard",
                            "must_fix": True, "reason": "fabricated"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st, parrot=True), tmp_path=tmp_path)
    assert text(out) == text(st) and not rep["fixes_accepted"]


def test_unverified_required_fix_holds(tmp_path):
    st = mk("people still got the balloon and went on")
    ai = FakeAI({"fixes": [{"start": 3, "end": 4, "text": "the ballot", "kind": "misheard", "must_fix": True,
                            "reason": "x"}], "names": [], "notes": ""})
    ear = FakeEar(st, truth={3: "uh", 4: "mm"}, p=0.3)          # the audio says nothing clear there
    out, rep = run(st, ai=ai, ear=ear, tmp_path=tmp_path)
    assert not rep["ok"] and "could not be verified" in rep["hold"]
    assert text(out) == text(st)


def test_unverified_optional_fix_is_dropped_without_hold(tmp_path):
    st = mk("people still got the balloon and went on")
    ai = FakeAI({"fixes": [{"start": 3, "end": 4, "text": "the ballot", "kind": "misheard", "must_fix": False,
                            "reason": "x"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st, truth={3: "uh", 4: "mm"}, p=0.3), tmp_path=tmp_path)
    assert rep["ok"] and text(out) == text(st) and len(rep["fixes_unverified"]) == 1


def test_removal_rejected_when_the_words_are_heard(tmp_path):
    st = mk("I was walking out. He was quite wasted.", speaker="defendant")
    ai = FakeAI({"fixes": [{"start": 4, "end": 7, "text": "", "kind": "hallucinated", "must_fix": True,
                            "reason": "x"}], "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st), tmp_path=tmp_path)
    assert text(out) == text(st) and len(rep["fixes_rejected"]) == 1


def test_invalid_fixes_are_dropped(tmp_path):
    st = mk("Did he not tell you", speaker="boyd") + mk("No sir", speaker="defendant", t0=3.0, i0=5)
    ai = FakeAI({"fixes": [{"start": 3, "end": 6, "text": "x y z w", "kind": "other", "must_fix": True,
                            "reason": "crosses speakers"},
                           {"start": 50, "end": 51, "text": "x", "kind": "other", "must_fix": True, "reason": "oob"}],
                 "names": [], "notes": ""})
    out, rep = run(st, ai=ai, ear=FakeEar(st), tmp_path=tmp_path)
    assert len(rep["fixes_invalid"]) == 2 and text(out) == text(st) and rep["ok"]


# ------------------------------------------------------------------ profanity, failures, cache


def test_profanity_censored_in_text_mild_words_stay(tmp_path):
    st = mk("that fucking guy, damn, what the hell")
    out, rep = run(st, tmp_path=tmp_path)
    assert rep["ok"]
    assert "f***ing" in text(out) and "damn," in text(out) and "hell" in text(out)


def test_ai_failure_holds(tmp_path):
    st = mk("It always happened in Georgia.")
    out, rep = run(st, ai=FakeAI(error="backend down"), tmp_path=tmp_path)
    assert not rep["ok"] and "could not run" in rep["hold"]


def test_cached_per_stream_no_second_ai_call_or_listen(tmp_path):
    st = mk("Well, this Texas.")
    ai = FakeAI({"fixes": [{"start": 1, "end": 2, "text": "this is Texas.", "kind": "missing_word",
                            "must_fix": True, "reason": "x"}], "names": [], "notes": ""})
    ear = FakeEar(st, truth={1: "this is"})
    out1, rep1 = run(st, ai=ai, ear=ear, tmp_path=tmp_path)
    calls, listens = ai.calls, ear.calls
    relabelled = [dict(x, speaker="boyd") for x in st]        # a render-watch relabel keeps the cache key
    out2, rep2 = run(relabelled, ai=ai, ear=ear, tmp_path=tmp_path)
    assert ai.calls == calls == 1 and ear.calls == listens
    assert rep2["cached"] and text(out1) == text(out2)
    assert (tmp_path / cp.CACHE_NAME).is_file()


def test_unchanged_words_keep_identity(tmp_path):
    st = mk("I'm telling you, that's the law.")
    out, rep = run(st, tmp_path=tmp_path)
    assert all(a is b for a, b in zip(st, out))


# ------------------------------------------------------------------ the judge itself


def test_judge_scores():
    rows = [{"w": w, "t": 10 + 0.2 * k, "e": 10.15 + 0.2 * k, "p": 0.9} for k, w in enumerate("this is Texas.".split())]
    v = cp.judge("this Texas.", "this is Texas.", rows, rows, 10.0, 10.6)
    assert v["status"] == "accepted"
    v = cp.judge("this is Texas.", "he was guilty.", rows, rows, 10.0, 10.6)
    assert v["status"] == "rejected"


def test_display_placeholder():
    assert cp.display_placeholder("[his name]") == "(his name)"
    assert cp.display_placeholder("") == ""
    assert cp.display_placeholder("[The Complainant]") == "(the complainant)"


def test_config_enables_caption_proof():
    cfg = load_config()
    assert (cfg.get("output.short.caption_proof") or {}).get("enabled") is True


def test_listen_windows_stay_inside_the_kept_stretch(tmp_path):
    st = mk("Well, this Texas.")
    ai = FakeAI({"fixes": [{"start": 1, "end": 2, "text": "this is Texas.", "kind": "missing_word",
                            "must_fix": True, "reason": "x"}], "names": [], "notes": ""})
    ear = FakeEar(st, truth={1: "this is"})
    asked = []

    def spy(a, b, prompt):
        asked.append((a, b))
        return ear(a, b, prompt)
    seg = (st[0]["src_t"] - 0.05, st[-1]["src_t"] + 0.3)          # the Short ends 0.3 s into "Texas."
    run(st, ai=ai, ear=spy, tmp_path=tmp_path, segments=[seg])
    assert asked and all(seg[0] - 1e-6 <= a and b <= seg[1] + 1e-6 for a, b in asked)


def test_partly_heard_fix_is_not_accepted(tmp_path):
    st = mk("Well, this Texas.")
    ai = FakeAI({"fixes": [{"start": 1, "end": 2, "text": "this is Texas.", "kind": "missing_word",
                            "must_fix": True, "reason": "x"}], "names": [], "notes": ""})
    ear = FakeEar(st, truth={1: "this is", 2: "a"})                 # the audio: "Well, this is a-"
    out, rep = run(st, ai=ai, ear=ear, tmp_path=tmp_path)
    assert not rep["fixes_accepted"] and text(out) == text(st)
    assert not rep["ok"]                                            # a required fix nobody could hear: hold


def test_a_prompted_decode_alone_does_not_prove_a_fix():
    """2026-10-05: 'anger.' -> 'any.' passed on a decode that was told to hear 'any'; it stays unverified,
    while a fix an untold decode hears is still accepted."""
    from boydclips import caption_proof as cp
    told = {"large-v3/exact": {"status": "accepted", "by": "prompted decode (confident)", "contradicted": False}}
    assert cp.combine(told)["status"] == "unverified"
    heard = {"medium.en/context": {"status": "accepted", "by": "unprompted decode", "contradicted": False}}
    assert cp.combine(heard)["status"] == "accepted"
