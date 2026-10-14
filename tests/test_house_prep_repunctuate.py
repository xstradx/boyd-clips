"""house_prep re-hears large-v3 run-on stretches (2026-10-08: mother and games captions came out lowercase with no
sentence ends for minutes, so caption lines mixed Boyd's question with the defendant's answer)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import house_prep as hp  # noqa: E402


def words(text: str, t0: float, step: float = 0.4) -> list[dict]:
    return [{"t": round(t0 + i * step, 3), "e": round(t0 + i * step + 0.3, 3), "w": w, "p": 0.9}
            for i, w in enumerate(text.split())]


class FakeModel:
    def __init__(self, text):
        self.text, self.calls = text, 0

    def transcribe(self, clip, **kw):
        self.calls += 1
        assert kw["condition_on_previous_text"] is False
        ws = [SimpleNamespace(start=i * 0.4, end=i * 0.4 + 0.3, word=" " + w, probability=0.9)
              for i, w in enumerate(self.text.split())]
        return [SimpleNamespace(words=ws)], None


@pytest.fixture(autouse=True)
def fake_audio(monkeypatch):
    import faster_whisper
    monkeypatch.setattr(faster_whisper, "decode_audio", lambda *a, **k: np.zeros(16000 * 200, np.float32))


RUN_ON = " ".join(["so", "you", "got", "off", "work", "no", "ma'am"] * 7)              # 49 words, no sentence end
FIXED = " ".join(["So", "you", "got", "off", "work?", "No,", "ma'am."] * 7)            # same words, 14 sentence ends


def test_run_ons_finds_only_long_unpunctuated_stretches():
    tw = words("All right. " + RUN_ON + ". Okay.", 0.0)
    assert hp.run_ons(tw) == [(2, 51)]
    assert hp.run_ons(words("All right. So what happened? We drove.", 0.0)) == []


def test_run_on_is_replaced_by_the_punctuated_rehearing():
    tw = words("All right. " + RUN_ON + " Okay.", 10.0)
    m = FakeModel(FIXED)
    out, redone = hp.repunctuate(m, Path("x.wav"), tw, 10.0, "prompt")
    assert m.calls == 1 and len(redone) == 1
    assert out[0]["w"] == "All" and out[-1]["w"] == "ma'am."    # the run's closing word is heard again with it
    assert hp._ends(out) == 1 + 14
    assert all(out[k]["t"] <= out[k + 1]["t"] for k in range(len(out) - 1))


class SequenceModel(FakeModel):
    """Each call hears the next text; the clip length shows how much context the pass gave it."""

    def __init__(self, texts):
        super().__init__("")
        self.texts, self.lengths = texts, []

    def transcribe(self, clip, **kw):
        self.text = self.texts[min(self.calls, len(self.texts) - 1)]
        self.lengths.append(len(clip))
        return super().transcribe(clip, **kw)


def test_still_run_on_after_one_pass_is_heard_again_with_more_context():
    tw = words("All right. " + RUN_ON + " Okay. Next one.", 10.0)
    half = " ".join(RUN_ON.split()[:42]) + " " + " ".join(FIXED.split()[42:])     # punctuated only at the tail
    m = SequenceModel([half, "All right. " + FIXED + " Next one."])
    out, redone = hp.repunctuate(m, Path("x.wav"), tw, 10.0, "p")
    assert m.calls == 2 and len(redone) == 2
    assert hp.run_ons(out) == []


def test_widen_adds_whole_sentences_on_each_side():
    tw = words("One two. Three four five six. Seven eight.", 0.0)
    assert hp._widen(tw, 2, 6, 0) == (2, 6)
    assert hp._widen(tw, 2, 6, 1) == (0, 8)
    assert hp._widen(tw, 2, 6, 3) == (0, 8)                                   # stops at the ends


def test_rehearing_that_drops_speech_or_adds_no_punctuation_is_not_kept():
    tw = words("All right. " + RUN_ON + " Okay.", 10.0)
    out, redone = hp.repunctuate(FakeModel("So. You. Got."), Path("x.wav"), tw, 10.0, "p")      # far fewer words
    assert redone == [] and out == tw
    out, redone = hp.repunctuate(FakeModel(RUN_ON), Path("x.wav"), tw, 10.0, "p")              # still run-on
    assert redone == [] and out == tw
