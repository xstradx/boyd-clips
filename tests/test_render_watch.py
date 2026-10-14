"""Watch the render: the plumbing around the vision brain call (the brain is mocked)."""

from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path

import pytest

from boydclips import llm, render_watch


# ----------------------------------------------------------------- sampling


def test_samples_cover_grid_open_cuts_sides_end_card_and_last_second():
    samples = render_watch.sample_times(20.0, [6.0, 13.3], end_card_s=17.0, sides=[9.1])
    times = [t for t, _ in samples]
    tags = {tag: [t for t, ts in samples if tag in ts] for tag in ("OPEN", "CUT-", "CUT+", "SIDE", "END CARD", "LAST")}
    assert times == sorted(times)
    assert all(b - a >= 0.2 for a, b in zip(times, times[1:]))
    assert tags["OPEN"][0] == 0.0 and max(tags["OPEN"]) >= 0.9
    assert tags["CUT-"] == [5.88, 13.18] and tags["CUT+"] == [6.12, 13.42]
    assert tags["SIDE"] == [9.1]                       # the tagged moment wins over the 9.0 grid frame
    assert 9.0 not in times
    assert tags["END CARD"] == [17.3]
    assert max(tags["LAST"]) == 19.95
    # one frame every 1.5 s at least
    assert all(any(abs(t - g) < 0.2 for t in times) for g in [k * 1.5 for k in range(13)] if g != 9.0)


def test_side_changes_only_where_the_caption_moves_half():
    cards = [{"side": "below", "start_s": 0.0}, {"side": "below", "start_s": 1.0},
             {"side": "above", "start_s": 2.0}, {"side": "above", "start_s": 3.0},
             {"side": "below", "start_s": 4.0}]
    assert render_watch.side_changes(cards) == [2.1, 4.1]
    assert render_watch.side_changes([{"side": "below", "start_s": 0.0}] * 3) == []


def test_cut_points_are_output_times_of_the_joins():
    assert render_watch.cut_points([[100.0, 104.0], [200.0, 203.5], [300.0, 301.0]]) == [4.0, 7.5]


def test_plan_lines_carry_output_time_and_speaker():
    plan = {"beats": [{"start_s": 10.0, "end_s": 12.0, "speaker": "boyd", "text": "Why?", "key": True},
                      {"start_s": 50.0, "end_s": 51.0, "speaker": "defendant", "text": "cut"}],
            "word_stream": [{"src_t": 10.0, "t": 0.05, "e": 0.3}, {"src_t": 11.5, "t": 1.55, "e": 1.9}]}
    assert render_watch.plan_lines(plan) == [{"t": [0.05, 1.9], "speaker": "boyd", "text": "Why?", "key_line": True}]


def test_plan_lines_state_where_each_caption_was_drawn():
    # 2ke8yWbgfnk:5258: the brain read the lawyer's grey seam cards as white
    # cards on the defendant's half; the placement is now stated per line.
    plan = {"beats": [{"start_s": 10.0, "end_s": 12.0, "speaker": "boyd", "text": "Or did he break in?"},
                      {"start_s": 13.0, "end_s": 15.0, "speaker": "other", "text": "He used a crowbar."}],
            "word_stream": [{"src_t": 10.0, "t": 0.0, "e": 0.4}, {"src_t": 11.8, "t": 1.8, "e": 2.0},
                            {"src_t": 13.0, "t": 2.1, "e": 2.5}, {"src_t": 14.8, "t": 3.9, "e": 4.2}],
            "captions": [{"side": "below", "start_s": 0.0}, {"side": "below", "start_s": 1.2},
                         {"side": "center", "start_s": 2.1}, {"side": "center", "start_s": 3.0}]}
    lines = render_watch.plan_lines(plan)
    assert lines[1]["speaker"] == "other" and lines[1]["caption"] == "seam"      # positive
    assert lines[0]["caption"] == "below"                                        # control: Boyd's own half


# ------------------------------------------------------------------ verdict


def test_a_critical_issue_holds_and_names_the_time():
    res = render_watch.verdict({"issues": [{"t": 23.1, "what": "caption on Boyd's half for his words", "severity": "critical"},
                                           {"t": 3.0, "what": "soft frame", "severity": "minor"}],
                                "first_second": {"stops_scroll": True, "why": "jumpsuit"}, "summary": "no"})
    assert res["ok"] is False
    assert [i["t"] for i in res["critical"]] == [23.1] and [i["t"] for i in res["minor"]] == [3.0]
    assert render_watch.hold_reason(res) == "render watch: 23.1s caption on Boyd's half for his words"
    lines = render_watch.review_lines(res)
    assert any("CRITICAL 23.1s" in ln for ln in lines) and any("minor 3.0s" in ln for ln in lines)


def test_minor_issues_only_pass_and_are_listed():
    res = render_watch.verdict({"issues": [{"t": 3.0, "what": "soft frame", "severity": "minor"}],
                                "first_second": {"stops_scroll": False, "why": "slow"}, "summary": "ok"})
    assert res["ok"] is True and res["critical"] == []
    lines = render_watch.review_lines(res)
    assert lines[0].startswith("  watch: PASS")
    assert "does NOT stop" in lines[1]
    assert any("minor 3.0s: soft frame" in ln for ln in lines)
    assert render_watch.review_lines(None) == []


# ----------------------------------------------------------- watch(), mocked


def _clip(tmp_path: Path, seconds: float = 4.0) -> Path:
    out = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=360x640:rate=10:duration={seconds}",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


class FakeAnalyzer:
    def __init__(self, reply):
        self.reply = reply
        self.seen = None

    def render_watch(self, user_text, sheets):
        self.seen = (json.loads(user_text), [Path(s) for s in sheets])
        assert all(Path(s).is_file() for s in sheets)
        return self.reply


PLAN = {"segments": [[100.0, 102.0], [200.0, 202.0]],
        "beats": [{"start_s": 100.0, "end_s": 102.0, "speaker": "boyd", "text": "Why a crowbar?"}],
        "word_stream": [{"src_t": 100.0, "t": 0.0, "e": 0.5}],
        "captions": [{"side": "below", "start_s": 0.0}, {"side": "above", "start_s": 2.5}]}


def test_disabled_watch_preserves_history_and_never_samples_or_repairs(tmp_path, monkeypatch):
    video = tmp_path / "short.mp4"
    video.write_bytes(b"existing render")
    old = '{"ok":true,"summary":"old vision pass"}'
    (tmp_path / "render_watch.json").write_text(old, encoding="utf-8")
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)

    def unexpected(*args, **kwargs):
        pytest.fail("disabled watch sampled, read source images, called a model or rerendered")

    monkeypatch.setattr(render_watch, "sample_times", unexpected)
    monkeypatch.setattr(render_watch, "extract_frames", unexpected)
    monkeypatch.setattr(render_watch, "story_context", unexpected)
    analyzer = FakeAnalyzer({})
    analyzer.render_watch = unexpected
    stream = [{"w": "Why?", "speaker": "boyd", "t": 0, "e": 1}]
    result, repair, failure = render_watch.watch_and_repair(
        lambda: render_watch.watch(analyzer, video, PLAN, 4, tmp_path), unexpected, stream)
    assert result["ok"] is None
    assert result["skipped"] == "model_vision_disabled"
    assert result["editorial_review_required"] is True
    assert result["frames"] == 0 and result["sheets"] == []
    assert repair is None and failure is None
    assert stream[0]["speaker"] == "boyd"
    historical = list(tmp_path.glob("render_watch.model-vision-history.*.json"))
    assert len(historical) == 1 and historical[0].read_text(encoding="utf-8") == old
    assert "unresolved" in render_watch.hold_reason(result)
    assert "NOT RUN" in render_watch.review_lines(result)[0]


def test_disabled_watch_missing_target_is_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: False)
    with pytest.raises(RuntimeError, match="no rendered video"):
        render_watch.watch(FakeAnalyzer({}), tmp_path / "missing.mp4", PLAN, 4, tmp_path)
    assert not (tmp_path / "render_watch.json").exists()


def test_watch_sends_sheets_and_plan_and_holds_on_critical(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)
    video = _clip(tmp_path)
    fake = FakeAnalyzer({"issues": [{"t": 2.6, "what": "caption on the wrong half", "severity": "critical"}],
                         "first_second": {"stops_scroll": False, "why": "static"}, "summary": "bad"})
    res = render_watch.watch(fake, video, PLAN, 4.0, tmp_path, end_card_s=3.0)
    payload, sheets = fake.seen
    assert payload["kept_lines"][0]["text"] == "Why a crowbar?"
    assert payload["cuts_s"] == [2.0] and payload["layout"] == {"top": "defendant", "bottom": "boyd"}
    assert len(sheets) == len(payload["sheets"]) >= 1
    assert res["ok"] is False and res["critical"][0]["t"] == 2.6
    saved = json.loads((tmp_path / "render_watch.json").read_text(encoding="utf-8"))
    assert saved["ok"] is False and saved["frames"] == res["frames"]
    assert not (tmp_path / "_watch_frames").exists()          # loose frames cleaned up


def test_watch_clean_render_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)
    video = _clip(tmp_path)
    fake = FakeAnalyzer({"issues": [], "first_second": {"stops_scroll": True, "why": "fine"}, "summary": "clean"})
    res = render_watch.watch(fake, video, PLAN, 4.0, tmp_path)
    assert res["ok"] is True and res["critical"] == [] and res["minor"] == []


def test_watch_fails_loudly_when_no_frame_can_be_read(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)
    bogus = tmp_path / "short.mp4"
    bogus.write_bytes(b"not a video")
    with pytest.raises(RuntimeError, match="could not extract a frame"):
        render_watch.watch(FakeAnalyzer({}), bogus, PLAN, 4.0, tmp_path)


# ------------------------------------------------------ the vision backend


def _backend(monkeypatch):
    monkeypatch.setattr(llm.shutil, "which", lambda name: "claude")
    return llm.ClaudeCliBackend(model="claude-opus-5-5", attempts=1)


def test_claude_cli_sends_images_as_base64_with_no_tools(monkeypatch, tmp_path):
    # Exercise the mocked transport independently of the disabled live policy.
    monkeypatch.setattr(llm, "model_vision_enabled", lambda: True)
    img = tmp_path / "sheet.jpg"
    img.write_bytes(b"\xff\xd8fakejpeg")
    seen = {}

    def run(cmd, input, **kw):  # noqa: A002
        seen["cmd"], seen["input"] = cmd, input
        out = "\n".join([json.dumps({"type": "system", "tools": []}),
                         json.dumps({"type": "result", "is_error": False,
                                     "result": json.dumps({"issues": [], "first_second": {"stops_scroll": True, "why": "x"},
                                                           "summary": "ok"})})])
        return subprocess.CompletedProcess(cmd, 0, out, "")

    monkeypatch.setattr(llm.subprocess, "run", run)
    data = _backend(monkeypatch).complete("sys", "look", render_watch.SCHEMA, "render_watch", images=[img])
    assert data["summary"] == "ok"
    cmd = seen["cmd"]
    assert cmd[cmd.index("--tools") + 1] == ""
    assert cmd[cmd.index("--input-format") + 1] == "stream-json"
    assert cmd[cmd.index("--output-format") + 1] == "stream-json"
    msg = json.loads(seen["input"])
    blocks = msg["message"]["content"]
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/jpeg"
    assert base64.b64decode(blocks[0]["source"]["data"]) == img.read_bytes()
    assert blocks[-1] == {"type": "text", "text": "look"}


def test_claude_cli_text_call_is_unchanged(monkeypatch):
    seen = {}

    def run(cmd, input, **kw):  # noqa: A002
        seen["cmd"], seen["input"] = cmd, input
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"is_error": False, "result": '{"summary": "t"}'}), "")

    monkeypatch.setattr(llm.subprocess, "run", run)
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}
    assert _backend(monkeypatch).complete("sys", "plain", schema, "x") == {"summary": "t"}
    assert "--input-format" not in seen["cmd"] and seen["input"] == "plain"
    assert seen["cmd"][seen["cmd"].index("--output-format") + 1] == "json"


def test_image_call_refused_on_a_backend_without_vision(tmp_path):
    from boydclips.analyze import Analyzer

    class TextOnly:
        name = "codex_cli"

        def complete(self, *a, **k):
            raise AssertionError("must not be called")

    class Cfg:
        def get(self, key, default=None):
            return default

    an = Analyzer.__new__(Analyzer)
    an.cfg, an.backend, an.calls_used, an.usage_events, an.prompt_versions = Cfg(), TextOnly(), 0, [], {}
    img = tmp_path / "s.jpg"
    img.write_bytes(b"x")
    with pytest.raises(llm.BackendError, match="cannot take images"):
        an.render_watch("{}", [img])


# ------------------------------------------- repair: relabel, re-render once

def _x6u_stream():
    """X6UHdjrHx0c:6317 at 20.3 s: Boyd's "from who?" smeared onto the defendant."""
    rows = [("I", 18.57, 18.69, "defendant"), ("had", 18.69, 18.77, "defendant"),
            ("borrow", 18.789, 19.01, "defendant"), ("some", 19.01, 19.19, "defendant"),
            ("money", 19.19, 19.43, "defendant"), ("from", 20.158, 20.198, "unknown"),
            ("who", 20.17, 20.35, "defendant"), ("from", 21.003, 21.07, "defendant"),
            ("my", 21.07, 21.49, "defendant"), ("mother-in-law", 21.49, 21.99, "defendant")]
    return [{"i": k, "t": t, "e": e, "w": w, "speaker": s} for k, (w, t, e, s) in enumerate(rows)]


def _reply(*critical):
    return {"issues": list(critical), "first_second": {"stops_scroll": True, "why": "x"}, "summary": "s"}


WRONG_SIDE = {"t": 20.26, "severity": "critical", "what": "'WHO' on the defendant's half; it is Boyd's question",
              "caption_fixes": [{"text": "from who?", "t": 20.26, "speaker": "boyd"}]}


def _brain(*replies):
    queue = list(replies)
    calls = []

    def watch_fn():
        calls.append(1)
        return render_watch.verdict(queue.pop(0))
    return watch_fn, calls


def test_a_named_wrong_side_caption_is_relabelled_and_rendered_once_more():
    from test_banger_short import live_caption_style
    from boydclips import captions
    stream = _x6u_stream()
    watch_fn, calls = _brain(_reply(WRONG_SIDE), _reply())
    renders = []

    def rerender():
        renders.append([w["speaker"] for w in stream])
        return None
    watched, repair, why = render_watch.watch_and_repair(watch_fn, rerender, stream)
    assert watched["ok"] is True and why is None
    assert len(renders) == 1 and len(calls) == 2                 # one re-render, watched again
    assert renders[0][5:7] == ["boyd", "boyd"]                   # relabelled BEFORE the re-render
    assert [(c["w"], c["from"], c["to"]) for c in repair["relabelled"]] == [("from", "unknown", "boyd"),
                                                                            ("who", "defendant", "boyd")]
    assert repair["rerendered"] is True and repair["unmatched"] == []
    # negative control: the defendant's own "from my mother-in-law" (0.7 s later) keeps its label
    assert [w["speaker"] for w in stream[7:]] == ["defendant"] * 3
    cards = captions.plan_captions(stream, dict(live_caption_style(), side_by_speaker={"defendant": "above", "boyd": "below"}))["cards"]
    assert {c["side"] for c in cards if c["speaker"] == "boyd"} == {"below"}


def test_a_clean_watch_needs_no_repair():
    stream = _x6u_stream()
    watch_fn, calls = _brain(_reply())
    watched, repair, why = render_watch.watch_and_repair(watch_fn, lambda: pytest.fail("no re-render"), stream)
    assert watched["ok"] and repair is None and why is None and len(calls) == 1


def test_a_non_caption_critical_issue_still_holds_without_a_rerender():
    stream = _x6u_stream()
    frozen = {"t": 5.0, "severity": "critical", "what": "frozen top tile"}
    watch_fn, calls = _brain(_reply(WRONG_SIDE, frozen))
    watched, repair, why = render_watch.watch_and_repair(watch_fn, lambda: pytest.fail("no re-render"), stream)
    assert watched["ok"] is False and repair is None and len(calls) == 1
    assert stream[6]["speaker"] == "defendant"                    # nothing relabelled


@pytest.mark.parametrize("fix", [{"text": "from whom", "t": 20.26, "speaker": "boyd"},    # no such words
                                 {"text": "from who", "t": 40.0, "speaker": "boyd"},      # nowhere near t
                                 {"text": "borrow some money", "t": 19.0, "speaker": "defendant"}])  # already right
def test_a_fix_that_changes_no_word_holds(fix):
    stream = _x6u_stream()
    watch_fn, calls = _brain(_reply(dict(WRONG_SIDE, caption_fixes=[fix])))
    watched, repair, why = render_watch.watch_and_repair(watch_fn, lambda: pytest.fail("no re-render"), stream)
    assert watched["ok"] is False and repair["rerendered"] is False and len(calls) == 1
    assert [w["speaker"] for w in stream] == [w["speaker"] for w in _x6u_stream()]


def test_a_repair_that_still_fails_the_second_watch_holds():
    stream = _x6u_stream()
    watch_fn, calls = _brain(_reply(WRONG_SIDE), _reply(WRONG_SIDE))
    renders = []
    watched, repair, why = render_watch.watch_and_repair(watch_fn, lambda: renders.append(1), stream)
    assert watched["ok"] is False and len(renders) == 1 and len(calls) == 2      # once, never a loop


def test_a_rerender_that_fails_qc_holds_with_its_reason():
    watch_fn, calls = _brain(_reply(WRONG_SIDE))
    watched, repair, why = render_watch.watch_and_repair(watch_fn, lambda: "Short QC failed: reveal", _x6u_stream())
    assert why == "Short QC failed: reveal" and len(calls) == 1


def test_x4fi_wait_a_minute_matches_across_multi_word_tokens():
    """X4fifbLpvYs:4400 at 27 s: "Wait a" was on the defendant's half."""
    stream = [{"t": 25.63, "e": 25.67, "w": "year olds.", "speaker": "defendant"},
              {"t": 25.63, "e": 26.099, "w": "Wait", "speaker": "defendant"},
              {"t": 26.099, "e": 26.699, "w": "a", "speaker": "defendant"},
              {"t": 27.588, "e": 27.628, "w": "minute.", "speaker": "boyd"},
              {"t": 27.588, "e": 27.759, "w": "You", "speaker": "boyd"}]
    changed, unmatched = render_watch.apply_caption_fixes(
        stream, [{"text": "Wait a minute. You", "t": 27.0, "speaker": "boyd"}])
    assert unmatched == [] and [c["w"] for c in changed] == ["Wait", "a"]
    assert stream[0]["speaker"] == "defendant"                  # "year olds." stays his


def test_the_schema_requires_a_repair_list_but_allows_no_repairs():
    item = render_watch.SCHEMA["properties"]["issues"]["items"]
    assert set(item['required']) == set(item['properties'])
    from jsonschema import validate
    validate({'t': 1., 'what': 'A soft source frame', 'severity': 'minor', 'caption_fixes': []}, item)
