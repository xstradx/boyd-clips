from pathlib import Path

import pytest

from boydclips import narrated_short_intro as intro
from boydclips.narrated_short_intro import NarratedIntroSpec, Shot


SCRIPT = (
    "This woman thought two years would make Judge Boyd go easy on her—"
    "then Boyd reads the evidence."
)
VOICE_DURATION = 5.407313


def approved_spec(tmp_path: Path) -> NarratedIntroSpec:
    voice = tmp_path / "perry_reads_the_evidence_selected_v3.mp3"
    voice.write_bytes(b"approved voice")
    return NarratedIntroSpec(
        voice_path=voice,
        text=SCRIPT,
        shots=(
            Shot(102.0, 1.38, "720:640:180:120"),
            Shot(106.0, 3.66, "720:640:220:160"),
            Shot(110.0, VOICE_DURATION, "720:640:260:180"),
        ),
        caption_cues=(
            (0.0, 1.38, "This woman thought two years"),
            (1.38, 3.26, "would make Judge Boyd go easy on her"),
            (3.66, VOICE_DURATION, "then Boyd reads the evidence"),
        ),
    )


def test_approved_narrator_cues_match_selected_script(tmp_path):
    approved_spec(tmp_path).validate(VOICE_DURATION)


def test_narrator_cues_reject_changed_spoken_words(tmp_path):
    good = approved_spec(tmp_path)
    changed = NarratedIntroSpec(
        good.voice_path,
        good.text,
        good.shots,
        good.caption_cues[:-1] + ((3.66, VOICE_DURATION, "then Boyd ignores the evidence"),),
    )
    with pytest.raises(ValueError, match="does not match"):
        changed.validate(VOICE_DURATION)


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda s: {"shots": (s.shots[0], Shot(106.0, 1.0, s.shots[1].crop), s.shots[2])}, "shot timing"),
        (
            lambda s: {
                "caption_cues": (
                    s.caption_cues[0],
                    (1.0, 3.26, s.caption_cues[1][2]),
                    s.caption_cues[2],
                )
            },
            "overlap",
        ),
        (
            lambda s: {
                "caption_cues": s.caption_cues[:-1]
                + ((3.66, VOICE_DURATION + 0.25, s.caption_cues[-1][2]),)
            },
            "narrator captions|voice range",
        ),
    ],
)
def test_rejects_nonmonotonic_overlap_and_out_of_range_timing(tmp_path, mutate, message):
    good = approved_spec(tmp_path)
    values = {
        "voice_path": good.voice_path,
        "text": good.text,
        "shots": good.shots,
        "caption_cues": good.caption_cues,
    }
    values.update(mutate(good))
    with pytest.raises(ValueError, match=message):
        NarratedIntroSpec(**values).validate(VOICE_DURATION)


def test_missing_voice_and_source_assets_fail_closed(tmp_path, monkeypatch):
    good = approved_spec(tmp_path)
    good.voice_path.unlink()
    with pytest.raises(FileNotFoundError, match="narration missing"):
        good.validate(VOICE_DURATION)

    good = approved_spec(tmp_path)
    missing_source = tmp_path / "missing-source.mp4"
    monkeypatch.setattr(intro.render, "probe_duration", lambda _path: VOICE_DURATION)
    with pytest.raises(FileNotFoundError, match="source video missing"):
        intro.render_moving_broll(
            missing_source, 100.0, good, tmp_path / "out.mp4", {"watermark": None}
        )


@pytest.mark.parametrize("source_start", [99.9, 109.6])
def test_runtime_rejects_shots_outside_local_source_bounds(tmp_path, monkeypatch, source_start):
    good = approved_spec(tmp_path)
    bounded = NarratedIntroSpec(
        good.voice_path,
        good.text,
        (Shot(source_start, VOICE_DURATION, "720:640:180:120"),),
        good.caption_cues,
    )
    source = tmp_path / "local-source.mp4"
    source.write_bytes(b"source")

    def duration(path):
        return VOICE_DURATION if Path(path) == good.voice_path else 10.0

    monkeypatch.setattr(intro.render, "probe_duration", duration)
    with pytest.raises(ValueError, match="outside the local source"):
        intro.render_moving_broll(
            source, 100.0, bounded, tmp_path / "out.mp4", {"watermark": None}
        )


def test_render_command_advances_real_source_and_maps_only_narrator_audio(tmp_path, monkeypatch):
    spec = approved_spec(tmp_path)
    source = tmp_path / "local-source.mp4"
    source.write_bytes(b"moving video")
    output = tmp_path / "narrated-intro.mp4"
    calls = []

    def duration(path):
        return 30.0 if Path(path) == source else VOICE_DURATION

    monkeypatch.setattr(intro.render, "probe_duration", duration)
    monkeypatch.setattr(intro.subprocess, "run", lambda cmd, check: calls.append((cmd, check)))

    record = intro.render_moving_broll(
        source, 100.0, spec, output, {"watermark": None, "preset": "fast", "crf": 20}
    )

    assert len(calls) == 1 and calls[0][1] is True
    cmd = calls[0][0]
    assert "-loop" not in cmd
    assert cmd.count(str(source)) == 3
    assert [cmd[i + 1] for i, value in enumerate(cmd) if value == "-ss"] == ["2.000", "6.000", "10.000"]
    assert [cmd[i + 1] for i, value in enumerate(cmd) if value == "-t"] == ["1.380", "2.280", "1.747"]
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph.count("setpts=PTS-STARTPTS") == 3
    assert "concat=n=3:v=1:a=0" in graph
    audio_maps = [cmd[i + 1] for i, value in enumerate(cmd) if value == "-map"]
    assert audio_maps == ["[v]", "3:a"]
    assert "0:a" not in audio_maps and "1:a" not in audio_maps and "2:a" not in audio_maps
    assert record["moving_source"] is True
    assert record["court_dialogue_captions"] is False
