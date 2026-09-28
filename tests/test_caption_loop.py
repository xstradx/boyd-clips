from boydclips.render import strip_caption_artifact


def test_caption_loop_collapses_to_one_pass():
    assert strip_caption_artifact("10 two 10 two 10 two 10 two 10 two 10") == "10 two"
    assert strip_caption_artifact("no no no no") == "no"


def test_real_phrases_are_untouched():
    for text in ("All right.", "no, no, no", "I did."):
        assert strip_caption_artifact(text) == text
    assert strip_caption_artifact("two two year olds") == "two two year olds"
    assert strip_caption_artifact("no no") == "no no"


def test_voiced_onset_finds_the_voice_after_an_early_mark():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import check_reveal
    env = [-80.0] * 100 + [-30.0] * 50            # voice starts at 1.00 s
    assert check_reveal.voiced_onset(env, 0.85) == 1.0
    assert check_reveal.voiced_onset(env, 0.10) is None   # more than 0.6 s of silence: no repair


def test_transcript_drops_caption_loop_tokens():
    from boydclips.transcribe import is_caption_loop
    assert is_caption_loop("10 two 10 two 10 two 10 two")
    assert is_caption_loop("10 two 10 two 10 two 10 two 10 two 10")          # cut off mid-loop
    for real in ("two", "year olds", ">> All right.", "no no", "two two year olds", "I did."):
        assert not is_caption_loop(real)


def test_caption_cards_break_at_turn_markers():
    from types import SimpleNamespace
    from boydclips import payoff_editor as pe
    from boydclips.render import Segment
    plan = SimpleNamespace(segments=[Segment(0, 10)])
    words = [SimpleNamespace(w="here"), SimpleNamespace(w="today"), SimpleNamespace(w=">> All"),
             SimpleNamespace(w="got")]
    stream = [{"i": i, "t": float(i)} for i in range(4)]
    assert pe.caption_hard_breaks(plan, stream, {}, words=words) == {2}
    assert pe.caption_hard_breaks(plan, stream, {}) == set()          # control: no words, no marker breaks


def test_speech_floor_follows_the_room_tone():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import check_reveal
    quiet_room = [-80.0] * 90 + [-47.0] * 10
    assert check_reveal.speech_floor(quiet_room) == -60.0        # -47 dB speech counts here
    noisy_room = [-50.0] * 90 + [-30.0] * 10
    assert check_reveal.speech_floor(noisy_room) == -45.0        # never looser than the cap
