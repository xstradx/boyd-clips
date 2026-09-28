import copy
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from boydclips import payoff_editor as editor
from boydclips.render import Segment
from boydclips.transcribe import Transcript, Word


EXCHANGE = [
    "Your next hearing is scheduled for Monday morning.",
    "Why did you never report after I gave you another chance?",
    "I thought the office would call me and I waited at home because I did not understand what I was supposed to do next.",
    "You can call the office and report over the phone every Monday morning.",
    "Okay.",
    "Reporting is so easy and you never even tried to contact that office.",
    "I understand that now but I was working every day and I thought that someone would eventually contact me about it.",
    "I revoke your probation and sentence you to eight months in state jail.",
    "Thank you.",
    "Your next appointment is on Monday morning.",
]


def fixture(script=EXCHANGE, step=0.3):
    words, t = [], 100.0
    for line in script:
        for token in line.split():
            words.append(Word(round(t, 4), token))
            t += step
        t += 0.7
    case = {"start_s": 100.0, "end_s": t + 2, "shortable": True}
    return words, case


def make(script=EXCHANGE, **kwargs):
    words, case = fixture(script)
    plan = editor.plan_short(case, "synthetic:100", words, **kwargs)
    return plan, words, case


def locked_moore_fixture():
    snapshot = json.loads((Path(__file__).parent / "fixtures/payoff_moore_locked.json").read_text(encoding="utf-8"))
    return snapshot, [Word(**word) for word in snapshot["words"]]


def test_permanent_moore_spec_keeps_the_winning_cut_points_and_argument():
    snapshot, words = locked_moore_fixture()
    plan = editor.plan_short(snapshot["case"], snapshot["case_key"], words)
    expected = snapshot["expected"]
    assert plan.ok, plan.refusal
    assert plan.as_dict()["segments"] == expected["segments"]
    assert [beat["role"] for beat in plan.beats] == expected["roles"]
    assert plan.duration_s == pytest.approx(expected["duration_s"])
    assert 45 <= plan.duration_s <= 59
    assert plan.body_text == expected["body_text"]
    assert plan.anchor == expected["anchor"]
    assert not plan.teaser and not plan.nonlinear
    editor.verify_continuity(plan, words, snapshot["case"])


def test_permanent_moore_spec_rejects_under_35_when_the_longer_fight_exists():
    snapshot, words = locked_moore_fixture()
    case = snapshot["case"]
    assert snapshot["expected"]["duration_s"] > 45
    case["short_segments"][1]["end_s"] = 8043.64
    assert sum(row["end_s"] - row["start_s"] for row in case["short_segments"]) < 35
    plan = editor.plan_short(case, snapshot["case_key"], words)
    assert not plan.ok and "expand the grilling and argument to 45-59" in plan.refusal


def test_permanent_moore_spec_rejects_replacing_the_in_window_jail_outcome():
    snapshot, words = locked_moore_fixture()
    case = snapshot["case"]
    # Leave the jail quote in metadata, but point at the court's motion/finding
    # discussion. Actual source words must determine whether the outcome exists.
    case["short_segments"][-1].update(start_s=8330.24, end_s=8332.52)
    plan = editor.plan_short(case, snapshot["case_key"], words)
    assert not plan.ok and "locked outcome beat" in plan.refusal


def two_block_fixture():
    words, case = fixture([
        "Reporting is so easy.", "I thought somebody would call me.",
        "You never even tried to contact that office.",
        "I sentence you to eight months in state jail.",
        "Your next appointment is on Monday.",
    ])
    lines = editor._lines(case, words)
    case["short_segments"] = [
        {"beat": "outcome_teaser", "start_s": lines[3].start, "end_s": lines[3].end},
        {"beat": "confrontation", "start_s": lines[0].start, "end_s": lines[2].end},
    ]
    return words, case


def three_beat_fixture():
    words, case = fixture([
        "Why did you never report?", "I was working every day.",
        "Reporting is so easy.", "You can call the office on Monday.",
        "I sentence you to eight months in state jail.",
    ])
    lines = editor._lines(case, words)
    case["short_segments"] = [
        {"beat": role, "start_s": lines[index].start, "end_s": lines[index].end}
        for role, index in zip(("press", "callout", "outcome"), (0, 2, 4))
    ]
    return words, case


def argument_fixture():
    words, case = fixture([
        "Why did you never report?",
        "I got a warrant and told probation that I had my children with me and that there was nobody else who could take care of them.",
        "They told you not to turn yourself in, or they told you that you needed to arrange care for your children before going to jail?",
        "I thought they were telling me to wait until somebody could take the children, and I spoke with my attorney because I did not know what to do.",
        "That is different from saying you were told not to report, and I need you to understand that you still had to follow the conditions of your probation.",
        "Reporting is so easy.", "I sentence you to eight months in state jail.",
    ], step=0.34)
    lines = editor._lines(case, words)
    case["short_segments"] = [
        {"beat": role, "start_s": lines[start].start, "end_s": lines[end].end}
        for role, start, end in (("press", 0, 0), ("argument", 1, 4), ("callout", 5, 5), ("outcome", 6, 6))
    ]
    return words, case


def test_locked_scene_keeps_the_argument_between_press_and_outcome():
    words, case = argument_fixture()
    plan = editor.plan_short(case, "synthetic:100", words)
    assert plan.ok, plan.refusal
    assert [beat["role"] for beat in plan.beats] == ["press", "argument", "callout", "outcome"]
    assert 45 <= plan.duration_s <= 59
    assert len(plan.segments) == 4
    assert "I got a warrant" in plan.body_text and "That is different from saying" in plan.body_text
    assert not plan.teaser and not plan.nonlinear
    assert plan.anchor["end_s"] == plan.segments[-1].end_s
    assert [word["src_t"] for word in plan.word_stream] == sorted(word["src_t"] for word in plan.word_stream)
    assert len(editor.caption_hard_breaks(plan, plan.word_stream)) == 3
    editor.verify_continuity(plan, words, case)


def test_three_isolated_sentences_are_rejected_as_too_short():
    words, case = three_beat_fixture()
    plan = editor.plan_short(case, "synthetic:100", words)
    assert not plan.ok and "expand the grilling and argument to 45-59" in plan.refusal


def test_scene_allows_a_short_silent_tail_but_not_the_next_spoken_line():
    words, case = argument_fixture()
    case["short_segments"][-1]["end_s"] += 0.2
    plan = editor.plan_short(case, "synthetic:100", words)
    assert plan.ok, plan.refusal
    case["short_segments"][-1]["end_s"] += 0.1
    plan = editor.plan_short(case, "synthetic:100", words)
    assert not plan.ok and "complete source line" in plan.refusal


@pytest.mark.parametrize("damage", ["sentence_first", "missing_callout", "extra_beat"])
def test_locked_three_beats_reject_another_shape(damage):
    words, case = three_beat_fixture()
    selected = case["short_segments"]
    if damage == "sentence_first":
        selected.insert(0, selected.pop())
    elif damage == "missing_callout":
        selected.pop(1)
    else:
        selected.append(dict(selected[-1]))
    plan = editor.plan_short(case, "synthetic:100", words)
    assert not plan.ok and "press, callout, outcome" in plan.refusal


def test_locked_three_beats_reject_filler_and_wrong_callout_text():
    words, case = three_beat_fixture()
    lines = editor._lines(case, words)
    with_filler = copy.deepcopy(case)
    with_filler["short_segments"][1]["end_s"] = lines[3].end
    plan = editor.plan_short(with_filler, "synthetic:100", words)
    assert not plan.ok and "reporting instructions" in plan.refusal
    wrong_callout = copy.deepcopy(case)
    wrong_callout["short_segments"][1].update(start_s=lines[3].start, end_s=lines[3].end)
    plan = editor.plan_short(wrong_callout, "synthetic:100", words)
    assert not plan.ok and "reporting instructions" in plan.refusal


def test_operator_two_block_cut_starts_on_outcome_and_keeps_callout_intact():
    words, case = two_block_fixture()
    plan = editor.plan_short(case, "synthetic:100", words)
    assert plan.ok, plan.refusal
    assert len(plan.segments) == len(plan.beats) == 2
    assert plan.beats[0]["text"] == "I sentence you to eight months in state jail."
    assert plan.beats[1]["text"] == ("Reporting is so easy. I thought somebody would call me. "
                                      "You never even tried to contact that office.")
    assert "appointment" not in plan.body_text
    assert plan.nonlinear and plan.teaser
    editor.verify_chronology(plan.as_dict())
    editor.verify_continuity(plan, words, case)
    source_ids = [token["i"] for token in plan.word_stream]
    break_at, = editor.caption_hard_breaks(plan, plan.word_stream)
    assert source_ids[:break_at] == sorted(source_ids[:break_at])
    assert source_ids[break_at:] == sorted(source_ids[break_at:])
    assert source_ids[break_at] < source_ids[0]
    assert plan.word_stream[break_at]["t"] == pytest.approx(plan.segments[0].duration)


@pytest.mark.parametrize("damage", ["third_block", "overlap", "false_teaser", "forward_order"])
def test_two_block_shape_rejects_other_jumps(damage):
    words, case = two_block_fixture()
    plan = editor.plan_short(case, "synthetic:100", words)
    data = plan.as_dict()
    if damage == "third_block":
        data["segments"].append(data["segments"][0])
    elif damage == "overlap":
        data["segments"][1][1] = data["segments"][0][0] + 1
    elif damage == "false_teaser":
        data["teaser"]["start_s"] += 0.1
    else:
        data["segments"].reverse()
    with pytest.raises(editor.ShortPlanError, match="exactly two distinct blocks"):
        editor.verify_chronology(data)


def test_operator_blocks_cannot_cut_words_or_claim_a_non_outcome_is_the_teaser():
    words, case = two_block_fixture()
    chopped = copy.deepcopy(case)
    chopped["short_segments"][0]["end_s"] -= 0.2
    plan = editor.plan_short(chopped, "synthetic:100", words)
    assert not plan.ok and "chops" in plan.refusal
    lines = editor._lines(case, words)
    false_outcome = copy.deepcopy(case)
    false_outcome["short_segments"][0].update(start_s=lines[4].start, end_s=lines[4].end)
    plan = editor.plan_short(false_outcome, "synthetic:100", words)
    assert not plan.ok and "complete 2-5 second outcome" in plan.refusal


def test_declared_two_blocks_must_match_the_selected_source_ranges():
    words, case = two_block_fixture()
    plan = editor.plan_short(case, "synthetic:100", words)
    case["short_segments"][1]["start_s"] += 0.3
    with pytest.raises(editor.ShortPlanError, match="operator selection"):
        editor.verify_continuity(plan, words, case)


def test_ends_on_complete_latest_outcome_and_drops_filler():
    plan, words, case = make()
    assert plan.ok, plan.refusal
    assert plan.duration_s < 25  # Do not fill the target with long excuses.
    assert plan.beats[0]["text"].startswith("Why did you never report")
    assert plan.beats[-1]["text"].endswith("eight months in state jail.")
    assert plan.word_stream[-1]["w"] == "jail."
    assert "call the office and report" not in plan.body_text
    assert "Okay." not in plan.body_text and "Monday" not in plan.body_text
    assert "I thought" not in plan.body_text and "I understand" not in plan.body_text
    editor.verify_continuity(plan, words, case)
    assert not plan.teaser and not plan.nonlinear and not plan.scores


def test_omitting_in_window_outcome_is_rejected_even_with_forged_anchor():
    plan, words, case = make()
    assert plan.ok
    endpoint = plan.beats[-1]["start_s"]
    plan.segments = [Segment(s.start_s, min(s.end_s, endpoint))
                     for s in plan.segments if s.start_s < endpoint]
    plan.anchor = {"kind": "outcome", "note": "already covered"}
    with pytest.raises(editor.ShortPlanError, match="outcome omitted"):
        editor.verify_continuity(plan, words, case)


def test_ending_mid_sentence_is_rejected():
    plan, words, case = make()
    plan.segments[-1].end_s -= 0.25
    with pytest.raises(editor.ShortPlanError, match="outcome omitted"):
        editor.verify_continuity(plan, words, case)


def test_reorder_and_declared_teaser_are_both_rejected():
    plan, _, _ = make()
    data = plan.as_dict()
    data["segments"].reverse()
    with pytest.raises(editor.ShortPlanError, match="overlap or reorder"):
        editor.verify_chronology(data)
    data = plan.as_dict()
    data["teaser"] = {"start_s": 120, "end_s": 121}
    with pytest.raises(editor.ShortPlanError, match="teasers"):
        editor.verify_chronology(data)


def test_only_one_short_response_survives_and_extra_dialogue_fails_validation():
    plan, words, case = make([
        "Why did you never report?", "I was working.",
        "I also had car trouble.", "Then I waited for a phone call.",
        "I sentence you to eight months in state jail.",
    ])
    assert plan.ok, plan.refusal
    assert "I was working." in plan.body_text
    assert "car trouble" not in plan.body_text and "waited" not in plan.body_text
    plan.segments = [Segment(plan.segments[0].start_s, plan.segments[-1].end_s)]
    with pytest.raises(editor.ShortPlanError, match="extra or long response"):
        editor.verify_continuity(plan, words, case)


def test_a_response_is_not_shortened_by_cutting_its_negation():
    plan, words, case = make(["Why did you never report?", "I did not refuse to report.",
                              "I sentence you to eight months in state jail."])
    assert plan.ok
    negation = next(w for w in words if w.w == "not")
    plan.segments = [Segment(plan.segments[0].start_s, negation.t),
                     Segment(negation.t + 0.3, plan.segments[-1].end_s)]
    with pytest.raises(editor.ShortPlanError, match="chops a line"):
        editor.verify_continuity(plan, words, case)


def test_moore_opening_and_outcome_survive_without_the_indigency_middle():
    plan, words, case = make([
        "You haven't done anything.",
        "I'm going to send you to eight months in the Bexar County Jail.",
        "Give you credit for any time served.",
        "There's a $2,000 fine time and money will run concurrently.",
        "And I'd like to address the fact that he is indigent and uh for purposes of the super fine that DPS may put on him.",
        "Um if the court he still is indigent, I'm courtapp appointed to him.",
        "All right, you'll have to file a motion.",
        "The court will hear and the court will make a finding.",
        "So, eight months in the Bexar County Jail give you credit for any time, sir.",
    ])
    assert plan.ok, plan.refusal
    assert plan.beats[0]["text"] == "You haven't done anything."
    assert "Give you credit for any time served." in plan.body_text
    assert "time and money will run concurrently." in plan.body_text
    assert "indigent" not in plan.body_text and "motion" not in plan.body_text
    assert "make a finding" not in plan.body_text
    assert plan.beats[-1]["text"].startswith("So, eight months in the Bexar County Jail")
    editor.verify_continuity(plan, words, case)


@pytest.mark.parametrize("script,reason", [
    (["Your next hearing is Monday.", "I sentence you to eight months in state jail."], "confrontation"),
    (["Why did you never report?", "I was busy working."], "no explicit outcome"),
    (["Why did you never report?", "If you fail again I could sentence you to eight months."], "no explicit outcome"),
    (["Why did you never report?", "I am asking for eight months in state jail."], "no explicit outcome"),
])
def test_refuses_weak_hook_and_missing_or_hypothetical_outcome(script, reason):
    plan, _, _ = make(script)
    assert not plan.ok and reason in plan.refusal


def test_last_actual_outcome_wins_over_prior_ruling_and_appeal_boilerplate():
    script = EXCHANGE[:-2] + ["I amend that sentence to ten months in state jail.",
                             "You have the right to appeal your sentence."]
    plan, _, _ = make(script)
    assert plan.ok, plan.refusal
    assert plan.beats[-1]["text"].startswith("I amend that sentence")
    assert plan.segments[-1].end_s == plan.anchor["end_s"]


def test_yes_no_answer_to_confrontation_is_retained():
    plan, _, _ = make(["Why did you never report?", "No ma'am.",
                       "I sentence you to eight months in state jail."])
    assert plan.ok, plan.refusal
    assert "No ma'am." in plan.body_text
    assert plan.duration_s < 25  # Target is not permission to pad a complete exchange.


def test_havent_done_anything_is_a_confrontation_not_an_acknowledgment():
    plan, _, _ = make(["You haven't done anything.",
                       "I'm going to send you to eight months in the county jail."])
    assert plan.ok, plan.refusal
    assert plan.beats[0]["text"] == "You haven't done anything."


def test_long_excuse_monologue_is_omitted_whole():
    plan, _, _ = make(["Why did you never report?", " ".join(["I was working every day."] * 45),
                       "I sentence you to eight months in state jail."], cfg={"max_duration_s": 200})
    assert plan.ok, plan.refusal
    assert plan.body_text.count("I was working every day.") == 1
    assert plan.duration_s < 25


def test_hard_cap_never_trims_the_outcome_to_fit():
    plan, _, _ = make(["Why did you never report?", "I was working.",
                       "I sentence you to eight months in state jail."], cfg={"max_duration_s": 2})
    assert not plan.ok and "59-second cap" in plan.refusal


def test_source_boundaries_and_separate_appearances_are_respected():
    words, case = fixture()
    payoff_start = next(w.t for w in words if w.w == "revoke") - 0.3
    case["story_windows"] = [[case["start_s"], payoff_start], [payoff_start, case["end_s"]]]
    plan = editor.plan_short(case, "synthetic:100", words)
    assert not plan.ok
    plan, words, case = make()
    case["end_s"] = plan.anchor["end_s"] - 0.2
    plan = editor.plan_short(case, "synthetic:100", words)
    assert not plan.ok and "incomplete" in plan.refusal


def test_producer_ranges_scores_and_teaser_tunables_do_not_control_new_editor():
    expected, words, case = make()
    case["producer_short_plan"] = {"decision": "SKIP", "sequence": [{"start_s": 100, "end_s": 105}]}
    case["hook_start_s"] = 100
    plan = editor.plan_short(case, "synthetic:100", words,
                             {"allow_teaser": True, "target_min_s": 50, "min_score": 100})
    assert plan.ok
    assert plan.as_dict()["segments"] == expected.as_dict()["segments"]


def test_keeps_unverified_audio_gap_and_trims_verified_dead_air():
    words, case = fixture(["Why did you never report?", "I was working.",
                           "I sentence you to eight months in state jail."])
    for word in words[6:]:
        word.t += 4
    case["end_s"] += 4
    retained = editor.plan_short(case, "synthetic:100", words, {"verified_audio_silences": []})
    trimmed = editor.plan_short(case, "synthetic:100", words,
                               {"verified_audio_silences": [[101.8, 106.5]]})
    assert retained.ok and trimmed.ok
    assert retained.duration_s > trimmed.duration_s + 3


def test_caption_words_match_kept_source_with_censorship_only():
    plan, words, _ = make(["Why did you never report?", "That damn excuse was bullshit.",
                           "I sentence you to eight months in state jail."])
    assert plan.ok
    for token in plan.word_stream:
        assert token["w"] == editor.censor(words[token["i"]].w)
    assert "bulls***" in plan.body_text
    assert "bullshit" not in json.dumps(plan.as_dict())


@pytest.mark.parametrize("two_blocks,wrapper_on", [(False, False), (True, False), ("three", False), ("three", True)])
def test_existing_render_path_gets_payoff_plan_without_old_editor_or_extra_models(tmp_path, monkeypatch, two_blocks, wrapper_on):
    from boydclips import captions, diarize, layout, pipeline, render, shorts_editor, short_wrapper
    from boydclips.config import load_config

    words, case = (argument_fixture() if two_blocks == "three" else
                   two_block_fixture() if two_blocks else fixture())
    case["producer_short_plan"] = {"decision": "SKIP", "sequence": [{"start_s": 100, "end_s": 105}]}
    case["approved_narrated_intro"] = {"text": "Never render this intro"}
    pipe = pipeline.Pipeline.__new__(pipeline.Pipeline)
    sh_cfg = copy.deepcopy(load_config().require("output.short"))
    assert sh_cfg["editor"] == "payoff_first"
    sh_cfg["wrapper"]["enabled"] = wrapper_on
    sh_cfg["cta"]["enabled"] = True  # Old config must not silently restore extras.
    sh_cfg["captions"]["enabled"] = False
    sh_cfg["captions"]["rail"]["enabled"] = False
    boom = Mock(side_effect=AssertionError("disabled path called"))
    monkeypatch.setattr(shorts_editor, "plan_short", boom)
    monkeypatch.setattr(diarize, "diarize", boom)
    pipe._caption_provider = boom
    pipe._plan_cta = boom
    pipe._render_approved_narrated_intro = boom
    pipe._judge_tile_map = Mock(return_value={"boyd": "bottom", "defendant": "top", "source": "fixture"})
    pipe._subject_anchors = Mock(return_value={})
    pipe._watermark_size = Mock(return_value=None)
    pipe._master_short_audio = Mock(return_value=None)
    pipe._short_render_qc = Mock(return_value=[{"gate": "mock_media", "ok": True}])
    pipe._produce_short_vertical_thumbnail = Mock(return_value=None)
    pipe.store = Mock()
    pipe.store.save_clip.return_value = "synthetic-short"
    monkeypatch.setattr(render, "detect_tile_crops", lambda *a: ("crop=390:348:125:186", "crop=390:348:765:186"))
    monkeypatch.setattr(render, "detect_silences", lambda *a, **kw: [])
    monkeypatch.setattr(layout, "composition_checks", lambda *a: [])
    monkeypatch.setattr(render, "visual_qc", lambda *a, **kw: {"ok": True, "checks": []})
    captured = {}

    def wrap_fixture(body, output, plan, composition, config, *, captions_path):
        assert body.name == "short_body.mp4" and output.name == "short.mp4"
        assert plan["segments"] == [[s.start_s, s.end_s] for s in captured["segments"]]
        assert config["captions"]["rail"]["mode"] == "karaoke"
        assert captured["ass_path"] is None
        return {"enabled": True, "duration_s": plan["duration_s"] - .4}

    wrapped = Mock(side_effect=wrap_fixture)
    monkeypatch.setattr(short_wrapper, "render_wrapper", wrapped)

    def render_fixture(source, offset, segments, config, ass_path, output, **kwargs):
        captured.update(segments=segments, config=config, output=output, extras=kwargs, ass_path=ass_path)
        return sum(s.duration for s in segments)

    monkeypatch.setattr(render, "render_short", render_fixture)
    result = {}
    pipe._short_v2(tmp_path / "synthetic.mp4", 0, case, "synthetic:100", {"short_title": "Fixture"},
                   tmp_path, sh_cfg, None, None, Transcript("synthetic", words), result)
    assert "short" in result, result.get("short_editor")
    assert result["short_editor"]["ruleset"] == editor.RULESET
    assert "producer_brain_source" not in result["short_editor"]
    assert captured["extras"]["cta"] is None
    assert captured["output"].name == ("short_body.mp4" if wrapper_on else "short.mp4")
    assert wrapped.call_count == int(wrapper_on)
    assert captured["config"]["cta"]["enabled"] is False
    assert sh_cfg["cta"]["enabled"] is True  # Caller configuration was not mutated.
    if two_blocks == "three":
        assert len(captured["segments"]) == 4
        assert [beat["role"] for beat in result["short"]["edit_plan"]["beats"]] == ["press", "argument", "callout", "outcome"]
        assert 45 <= result["short"]["edit_plan"]["duration_s"] <= 59
        assert not result["short"]["edit_plan"]["teaser"]
        assert result["short"]["edit_plan"]["beats"][-1]["text"].endswith("state jail.")
    elif two_blocks:
        assert result["short"]["edit_plan"]["beats"][0]["text"].endswith("state jail.")
        assert len(captured["segments"]) == 2
        assert result["short"]["edit_plan"]["beats"][-1]["text"].endswith("office.")
    else:
        assert result["short"]["edit_plan"]["beats"][-1]["text"].endswith("state jail.")
    saved = json.loads((tmp_path / "short_plan.json").read_text(encoding="utf-8"))
    assert saved["segments"] == [[s.start_s, s.end_s] for s in captured["segments"]]
    boom.assert_not_called()
