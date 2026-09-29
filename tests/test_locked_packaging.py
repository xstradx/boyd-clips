import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from boydclips import locked_packaging as locked, thumbnail, readiness, upload_packaging
from boydclips.transcribe import Transcript, Word


TEXT = "Why did you never report? I revoke your probation. I sentence you to eight months in state jail."
FIELDS = {"violation": "never reporting", "outcome": "eight months", "hook_line": "Why did you never report?"}


def test_three_source_concepts_have_distinct_copy_and_case_evidence():
    pkg = locked.build(FIELDS, TEXT)
    pairs = locked.validate(pkg)
    assert "failure to report" in pairs["A"]["title"]
    assert "Orders Jail Time After a failure to report" in pairs["B"]["title"]
    assert "Why did you never report?" in pairs["C"]["title"]
    assert "Eight Months" in pairs["C"]["title"]
    assert pairs["A"]["thumbnail_yellow_words"] == ["NEVER", "REPORT?"]
    assert pairs["B"]["thumbnail_text"] == "EIGHT MONTHS IN JAIL"
    assert pairs["C"]["thumbnail_text"] == "NEVER REPORTING"
    assert pkg["recommended_pair"] == "B"
    assert pkg["longform_title"] == pkg["short_title"] == pairs["B"]["title"]
    assert len({p["layout"] for p in pairs.values()}) == 3
    assert len({p["title"] for p in pairs.values()}) == 3
    assert len({p["thumbnail_text"] for p in pairs.values()}) == 3
    assert pkg["copy_version"] == locked.COPY_VERSION
    assert pkg["claim_evidence"]["court_action_quote"] == "I sentence you to eight months in state jail."


def test_porus_copy_keeps_context_and_legacy_receipt():
    text="Why are you texting her? You violated the protective order. Now you're going to prison. The court will sentence you to four years in prison."
    fields={'violation':'protective order violation','outcome':'four years in prison','hook_line':'Why are you texting her?'}
    pkg=locked.build(fields,text);a,b,c=pkg['packaging_pairs']
    assert a['thumbnail_text']=='WHY ARE YOU TEXTING HER?'
    assert a['thumbnail_yellow_words']==['TEXTING','HER?']
    assert b['thumbnail_text']=="NOW YOU'RE GOING TO PRISON"
    assert c['thumbnail_text']=='PROTECTIVE ORDER VIOLATION'
    assert pkg['recommended_pair']=='C'
    assert 'sourced question' in pkg['recommendation_reason']
    assert 'protective order violation' in a['title']
    assert 'Orders Prison Time After a protective order violation' in b['title']
    assert "Now You're Going to Prison" in c['title']
    assert pkg['short_cover_text']=='FOUR YEARS'
    old=locked._legacy_build({'violation':'you kept contacting her',
                              'outcome':'four years in prison','hook_line':'Why are you texting her?'},text)
    assert locked.validate(old)['C']['thumbnail_text']=='VIOLATED NO-CONTACT ORDER'
    with pytest.raises(ValueError,match='2-5'):
        locked.build({**fields,'hook_line':'Then why are you texting her all those times?'},text)


@pytest.mark.parametrize("fields,text", [
    ({**FIELDS, "title": "cute writer title"}, TEXT),
    ({**FIELDS, "hook_line": "The moon is cheese"}, TEXT),
    ({**FIELDS, "violation": "stole a car"}, TEXT),
    ({**FIELDS, "outcome": "ten months"}, TEXT),
    ({**FIELDS, "outcome": "state jail"}, TEXT),
    (FIELDS, "Why did you never report? If I revoke your probation I could sentence you to eight months in state jail."),
    (FIELDS, "Why did you never report? I will not revoke your probation. You could get eight months in state jail."),
])
def test_hallucinated_extra_hypothetical_and_dropped_duration_fields_fail(fields, text):
    with pytest.raises(ValueError):
        locked.build(fields, text)


def test_sentence_branch_and_censoring():
    pkg = locked.build(FIELDS, TEXT.replace("I revoke your probation. ", ""))
    assert "Orders Jail Time" in pkg["longform_title"]
    fields = {**FIELDS, "hook_line": "That's bullshit!"}
    pkg = locked.build(fields, "That's bullshit! " + TEXT)
    assert "bullshit" not in json.dumps(pkg).lower()


def test_non_sentence_decision_recommends_question_concept():
    text = "Why did you contact her? The protective order remains in place. I deny the motion."
    fields = {"violation": "protective order contact", "outcome": "deny the motion",
              "hook_line": "Why did you contact her?"}
    pkg = locked.build(fields, text)
    assert pkg["recommended_pair"] == "A"
    assert pkg["upload_policy"]["fallback_pair"] == "A"
    assert pkg["packaging_pairs"][1]["thumbnail_text"] == "DENY THE MOTION"
    assert "protective order" in pkg["packaging_pairs"][0]["title"]
    assert "Jail" not in json.dumps(pkg)


def test_unsupported_claim_and_swapped_pair_are_refused():
    with pytest.raises(ValueError, match="unsupported"):
        locked.build({**FIELDS, "violation": "stole a car"}, TEXT)
    pkg = locked.build(FIELDS, TEXT)
    pkg["packaging_pairs"][0]["title"] = pkg["packaging_pairs"][1]["title"]
    with pytest.raises(ValueError, match="packaging_pairs"):
        locked.validate(pkg)


def test_negated_violation_cannot_be_presented_as_a_proven_violation():
    text = "Why did you contact her? You did not violate the protective order. I deny the motion."
    fields = {"violation": "protective order violation", "outcome": "deny the motion",
              "hook_line": "Why did you contact her?"}
    with pytest.raises(ValueError, match="unproven violation"):
        locked.build(fields, text)


def test_extraction_schema_is_fields_plus_proof_quotes_and_no_writer_context():
    from boydclips.analyze import Analyzer
    analyzer = Analyzer.__new__(Analyzer)
    analyzer.prompt_versions = {}
    analyzer._complete = Mock(return_value=FIELDS)
    assert analyzer.packaging_fields(TEXT) == FIELDS
    args = analyzer._complete.call_args.args
    assert args[0] == "packaging_fields"
    assert set(args[-1]["properties"]) == {"violation", "outcome", "hook_line",
                                           "issue_quote", "outcome_quote"}
    assert args[-1]["additionalProperties"] is False
    assert "not titles" in args[2]


def test_case_bound_cache_reuses_fields_but_never_saved_writer_pairs(tmp_path):
    transcript = Transcript("video", [Word(i, w) for i, w in enumerate(TEXT.split())])
    case = {"start_s": 0, "end_s": 100,
            "packaging_pairs": [{"label": "B", "title": "Movie joke"}]}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS))
    first = locked.produce(analyzer, transcript, case, "video:0", tmp_path)
    assert first == locked.produce(analyzer, transcript, case, "video:0", tmp_path)
    assert analyzer.packaging_fields.call_count == 1
    locked.produce(analyzer, transcript, case, "different:0", tmp_path)
    assert analyzer.packaging_fields.call_count == 2
    bad = copy.deepcopy(first)
    bad["packaging_pairs"][1]["title"] = "Cute writer title"
    with pytest.raises(ValueError, match="changed"):
        locked.validate(bad)


@pytest.mark.parametrize("editor,enabled", [("payoff_first", True), ("v2", True), ("legacy", False)])
def test_every_produce_route_uses_locked_packaging(tmp_path, monkeypatch, editor, enabled):
    from test_vertical_source import _harness, _case, _docket
    pipe = _harness(tmp_path, monkeypatch, [], {}, vertical="ok")
    pipe.cfg._data["output"]["short"]["editor"] = editor
    pipe.cfg._data["analysis"]["producer_brain"]["enabled"] = enabled
    pipe._short_legacy = pipe._short_v2
    pipe._analyzer.producer_plan.side_effect = AssertionError("writer brain called")
    pipe._analyzer.package.side_effect = AssertionError("creative packager called")
    result = pipe.produce(_docket(), {**_case(), "packaging_pairs": [{"label": "B", "title": "Movie joke"}]},
                          prepared_plan={"packaging": {"title": "Old creative title"}})
    assert result["package"]["packaging_mode"] == locked.VERSION
    assert result["package"]["recommended_pair"] == "B"
    pipe._analyzer.producer_plan.assert_not_called()
    pipe._analyzer.package.assert_not_called()


@pytest.fixture
def rendered(tmp_path, monkeypatch):
    # Real compositor subprocesses, isolated synthetic source tiles. Different
    # pixels above the caption band prove layout changes, not just word swaps.
    frame = tmp_path / "frame.png"
    image = Image.new("RGB", (1280, 720), "green")
    image.paste(Image.new("RGB", (640,720), "blue"), (640,0))
    image.save(frame)
    monkeypatch.setattr(thumbnail, "_sharpest_frame", lambda *a: frame)
    monkeypatch.setattr(thumbnail.render, "detect_tile_crops",
                        lambda *a: ("crop=640:720:0:0", "crop=640:720:640:0"))
    monkeypatch.setattr(thumbnail, "_judge_tile_side", lambda *a: ("right", "fixture identity"))
    # Frame prep is shared (thumbnail.prepare_packaging_frames) since 2026-09-28.
    monkeypatch.setattr(thumbnail, "subject_face", lambda *a: (210,160,160,180))
    monkeypatch.setattr(thumbnail, "choose_frame", lambda candidates,*a: candidates[0])
    pkg = locked.build(FIELDS, TEXT, titles=BRAIN)     # readiness needs the current title prompt
    result = thumbnail.build_locked_pairs(tmp_path / "source.mp4", 0, {"hook_start_s": 0}, pkg, tmp_path, {})
    return pkg, result


def test_three_actual_layouts_and_copy_binding(rendered):
    pkg, result = rendered
    assert Path(result["file_path"]).name == "B.png"
    panels = []
    for label in "ABC":
        with Image.open(result["candidates"][label]) as im:
            assert im.size == (1280, 720)
            panels.append(im.crop((0, 0, 1280, 220)).tobytes())
    assert len(set(panels)) == 3
    assert result['variants']['A']['geometry']['arrow_on_defendant']
    assert result['variants']['C']['geometry']['banner_only']
    data = {"packaging": pkg, "outputs": {"thumbnail": result,
            "longform": {"file_path": "longform.mp4"}, "short": {"file_path": "short.mp4"}}}
    # The (disabled) compositor still draws an arrow on B. Nathan 2026-09-28:
    # the arrow is on A ONLY, so readiness now refuses that B.
    assert result['variants']['B']['geometry']['arrow_on_defendant']
    with pytest.raises(readiness.ReadinessError, match="B must not carry an arrow"):
        readiness._require_packaging_pairs(data)
    result['variants']['B']['geometry']['arrow_on_defendant'] = False
    assert set(readiness._require_packaging_pairs(data)) == set("ABC")
    result['variants']['A']['geometry']['arrow_on_defendant'] = False
    with pytest.raises(readiness.ReadinessError, match="A requires the defendant arrow"):
        readiness._require_packaging_pairs(data)
    result['variants']['A']['geometry']['arrow_on_defendant'] = True
    result["variants"]["C"]["title"] = pkg["packaging_pairs"][0]["title"]
    with pytest.raises(readiness.ReadinessError, match="locked title"):
        readiness._require_packaging_pairs(data)


def test_readiness_refuses_stale_title_prompt_and_weak_click_copy(rendered):
    """2026-09-28 audit: a v4-prompt package whose A scored 5 said ready:true."""
    pkg, result = rendered
    result['variants']['B']['geometry']['arrow_on_defendant'] = False
    data = {"packaging": pkg, "outputs": {"thumbnail": result,
            "longform": {"file_path": "longform.mp4"}, "short": {"file_path": "short.mp4"}}}
    assert set(readiness._require_packaging_pairs(data)) == set("ABC")          # positive control
    pkg["click_check"] = {"scores": {}, "min_required": locked.CLICK_MIN, "weak": ["A"]}
    with pytest.raises(readiness.ReadinessError, match="click check scored A"):
        readiness._require_packaging_pairs(data)
    pkg["click_check"]["weak"] = []
    pkg["title_source"] = "brain-titles-2026-09-28-v4"
    locked.validate(pkg)                           # validate() still accepts the old prompt ...
    with pytest.raises(readiness.ReadinessError, match="stale copy - rebuild"):
        readiness._require_packaging_pairs(data)    # ... readiness does not


def test_non_b_recommendation_sets_thumbnail_receipt_file_path(rendered, tmp_path):
    text = "Why did you contact her? The protective order remains in place. I deny the motion."
    fields = {"violation": "protective order contact", "outcome": "deny the motion",
              "hook_line": "Why did you contact her?"}
    pkg = locked.build(fields, text)
    assert pkg["recommended_pair"] == "A"
    result = thumbnail.build_locked_pairs(tmp_path / "source.mp4", 0,
                                           {"hook_start_s": 0}, pkg, tmp_path, {})
    assert result["file_path"] == result["candidates"]["A"]
    assert result["recommended_pair"] == "A"


def test_old_or_word_swap_layouts_cannot_pass_as_locked(rendered):
    pkg, result = rendered
    result["variants"]["B"]["geometry"]["arrow_on_defendant"] = False   # arrow is A only
    result["variants"]["C"]["layout"] = result["variants"]["A"]["layout"]
    with pytest.raises(readiness.ReadinessError, match="wrong locked layout"):
        readiness._require_candidates(result)
    result["variants"]["C"]["layout"] = locked.LAYOUTS["C"]
    result["candidates"]["C"] = result["candidates"]["A"]
    result["variants"]["C"]["sha256"] = result["variants"]["A"]["sha256"]
    with pytest.raises(readiness.ReadinessError, match="three different images"):
        readiness._require_candidates(result)


def test_upload_native_test_or_b_fallback_never_uploads_more_videos(rendered, tmp_path, monkeypatch):
    pkg, result = rendered
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    prepared = upload_packaging.prepare({"packaging": pkg, "thumbnails": result["candidates"],
        "manifest_path": str(tmp_path / "case" / "manifest.json"), "selected_label": "B"})
    assert prepared["selected_label"] == "B"
    assert prepared["selected_pair"]["title"] == pkg["packaging_pairs"][1]["title"]
    publisher = SimpleNamespace(publish=Mock(side_effect=AssertionError("no second upload")),
        test_and_compare=Mock(return_value={"status": "running", "video_id": "one-video",
                         "labels": ["A", "B", "C"], "matched_pairs": True, "verified": True}))
    receipt = upload_packaging.apply(publisher, "one-video", prepared)
    assert receipt["status"] == "running"
    assert [v["label"] for v in publisher.test_and_compare.call_args.args[1]] == list("ABC")
    publisher.test_and_compare.return_value = {"status": "unavailable", "reason": "channel ineligible"}
    receipt = upload_packaging.apply(publisher, "one-video", prepared)
    assert receipt["status"] == "fallback_B"
    assert all(Path(path).is_file() for path in receipt["saved"])
    publisher.publish.assert_not_called()
    publisher.test_and_compare.return_value = {"status": "running", "video_id": "another-video"}
    with pytest.raises(ValueError, match="same video"):
        upload_packaging.apply(publisher, "one-video", prepared)


def test_reviewed_a_can_be_fallback_without_changing_b_recommendation(rendered, tmp_path, monkeypatch):
    pkg, result = rendered
    monkeypatch.setattr(upload_packaging, "desktop", lambda: tmp_path / "Desktop")
    prepared = upload_packaging.prepare({"packaging": pkg, "thumbnails": result["candidates"],
        "manifest_path": str(tmp_path / "case" / "manifest.json"), "selected_label": "A",
        "title": pkg["packaging_pairs"][0]["title"]})
    assert prepared["recommended_pair"] == "B"
    assert prepared["selected_label"] == "A"
    receipt = upload_packaging.apply(SimpleNamespace(), "one-video", prepared)
    assert receipt["status"] == "fallback_A" and receipt["pair"] == "A"
    assert all(Path(path).is_file() for path in receipt["saved"])
    with pytest.raises(ValueError, match="selected upload title"):
        upload_packaging.prepare({"packaging": pkg, "thumbnails": result["candidates"],
            "manifest_path": str(tmp_path / "case" / "manifest.json"), "selected_label": "A",
            "title": pkg["packaging_pairs"][1]["title"]})
    with pytest.raises(ValueError, match="selected upload thumbnail"):
        upload_packaging.prepare({"packaging": pkg, "thumbnails": result["candidates"],
            "manifest_path": str(tmp_path / "case" / "manifest.json"), "selected_label": "A",
            "thumbnail": result["candidates"]["B"]})


# --- brain-written titles (2026-09-28: replace the fixed templates) ---------

BRAIN = {"A": "Judge Boyd Grills Man Who Never Reported to Probation",
         "B": "Judge Boyd Revokes Probation and Gives Him EIGHT MONTHS",
         "C": "Judge Boyd SNAPS at Probationer Who Skipped Every Check-In"}


def test_brain_titles_replace_templates_and_validate():
    pkg = locked.build(FIELDS, TEXT, titles=BRAIN, forbidden=("Rodriguez",))
    pairs = locked.validate(pkg)
    assert [pairs[k]["title"] for k in "ABC"] == [BRAIN[k] for k in "ABC"]
    assert pkg["longform_title"] == BRAIN[pkg["recommended_pair"]]
    tampered = copy.deepcopy(pkg)
    tampered["packaging_pairs"][0]["title"] = "Judge Boyd Something Else Entirely"
    with pytest.raises(ValueError):
        locked.validate(tampered)


@pytest.mark.parametrize("patch, msg", [
    ({"B": "Judge Boyd Revokes Probation After He Never Reported"}, "must state the sentence"),
    ({"A": "Judge Boyd Grills Rodriguez About Never Reporting"}, "uses a name"),
    ({"C": "x" * 71}, "chars"),
    ({"C": BRAIN["A"]}, "must differ"),
    ({"A": "Judge Boyd GRILLS MAN WHO NEVER REPORTED"}, "ALL-CAPS"),
])
def test_brain_titles_rejected_when_they_break_rules(patch, msg):
    with pytest.raises(ValueError, match=msg):
        locked.build(FIELDS, TEXT, titles={**BRAIN, **patch}, forbidden=("Rodriguez",))


def test_description_line_is_the_checked_copy_not_the_raw_court_quote():
    """2026-09-28 audit: line 1 was 'The court states: "Court will deny the
    motion. Uh alter and amend ..."' - raw court talk with fillers."""
    text = "Why did you never report? Uh I revoke your probation. I sentence you to eight months in state jail."
    pkg = locked.build(FIELDS, text, titles={**BRAIN, "B_thumb": "EIGHT MONTHS IN JAIL"})
    assert pkg["summary"] == f"{BRAIN[pkg['recommended_pair']]}. Outcome: Eight months in jail."
    assert "court states" not in pkg["summary"].lower() and "Uh" not in pkg["summary"]
    assert pkg["claim_evidence"]["court_action_quote"] == "I sentence you to eight months in state jail."
    rude = locked.build({**FIELDS, "hook_line": "That's bullshit!"}, "That's bullshit! " + TEXT)
    assert "bullshit" not in rude["summary"].lower()
    assert pkg["upload_policy"]["fallback_files"] == ["A.jpg", "C.jpg"]   # the generated names


def test_duration_digits_count_as_the_sentence():
    ok = {**BRAIN, "B": "Judge Boyd Revokes Probation and Gives Him 8 Months"}
    assert locked.build(FIELDS, TEXT, titles=ok)["brain_titles"]["B"].endswith("8 Months")


def _transcript():
    words = [Word(t=float(i), w=w) for i, w in enumerate(TEXT.split())]
    return SimpleNamespace(words=words)


def test_produce_asks_brain_retries_once_and_caches(tmp_path):
    case = {"start_s": 0, "end_s": 100, "defendant_name": "State of Texas v. Juan Rodriguez"}
    bad = {**BRAIN, "A": "Judge Boyd Grills Rodriguez"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(side_effect=[bad, BRAIN]))
    pkg = locked.produce(analyzer, _transcript(), case, "k", tmp_path)
    assert pkg["brain_titles"] == BRAIN
    assert analyzer.packaging_titles.call_count == 2
    assert "uses a name" in analyzer.packaging_titles.call_args_list[1].args[1]
    assert "Rodriguez" in analyzer.packaging_titles.call_args_list[0].args[0]["names_to_avoid"]
    locked.produce(analyzer, _transcript(), case, "k", tmp_path)     # cached: no new call
    assert analyzer.packaging_titles.call_count == 2


def test_produce_fails_loudly_when_brain_titles_keep_breaking_rules(tmp_path):
    case = {"start_s": 0, "end_s": 100}
    bad = {**BRAIN, "B": "Judge Boyd Revokes Probation After He Never Reported"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(return_value=bad))
    with pytest.raises(ValueError, match="failed the title rules three times"):
        locked.produce(analyzer, _transcript(), case, "k", tmp_path)


# --- quote-grounded fields (2026-09-28: regex gates rejected true facts) -----

GYOS = ("She was unsuccessfully discharged from the treatment unit. Why did you stop? "
        "I relapsed. Okay. Two years deferred adjudication.")


def test_quoted_fields_accept_true_facts_the_regex_path_rejected():
    fields = {"violation": "unsuccessful treatment discharge", "outcome": "Two years deferred adjudication",
              "hook_line": "Why did you stop?",
              "issue_quote": "She was unsuccessfully discharged from the treatment unit",
              "outcome_quote": "Okay. Two years deferred adjudication."}
    pkg = locked.build(fields, GYOS)
    assert pkg["claim_evidence"]["court_action_quote"] == "Okay. Two years deferred adjudication."
    with pytest.raises(ValueError):              # the old path could not prove it
        locked.build({k: fields[k] for k in ("violation", "outcome", "hook_line")}, GYOS)


@pytest.mark.parametrize("patch, msg", [
    ({"issue_quote": "She was discharged for smoking in the unit"}, "not copied exactly"),
    ({"outcome_quote": "Okay. Two years deferred adjudication."[:0] + "I relapsed. Okay."}, "not inside outcome_quote"),
    ({"outcome": "", "outcome_quote": ""}, "no court decision"),
])
def test_quoted_fields_reject_invented_or_missing_proof(patch, msg):
    fields = {"violation": "unsuccessful treatment discharge", "outcome": "Two years deferred adjudication",
              "hook_line": "Why did you stop?",
              "issue_quote": "She was unsuccessfully discharged from the treatment unit",
              "outcome_quote": "Okay. Two years deferred adjudication.", **patch}
    with pytest.raises(ValueError, match=msg):
        locked.build(fields, GYOS)


def test_no_decision_is_not_retried(tmp_path):
    none = {"violation": "never reporting", "outcome": "", "hook_line": "Why did you never report?",
            "issue_quote": "Why did you never report?", "outcome_quote": ""}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=none), packaging_titles=Mock())
    with pytest.raises(locked.NoDecision):
        locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_fields.call_count == 1
    analyzer.packaging_titles.assert_not_called()


def test_brain_thumb_text_replaces_dead_charge_labels():
    copy = {**BRAIN, "B_thumb": "8 months in jail", "C_banner": "never reported"}
    pairs = locked.validate(locked.build(FIELDS, TEXT, titles=copy))
    assert pairs["B"]["thumbnail_text"] == "8 MONTHS IN JAIL"
    assert pairs["C"]["thumbnail_text"] == "NEVER REPORTED"


@pytest.mark.parametrize("patch, msg", [
    ({"B_thumb": "Motion to revoke granted"}, "jargon"),
    ({"B_thumb": "Probation revoked"}, "must state the sentence"),
    ({"C_banner": "ASSAULT FAMILY HOUSEHOLD MEMBER"}, "2-5 words"),
    ({"C_banner": "stole a truck"}, "no word from the hearing"),
])
def test_brain_thumb_text_rules(patch, msg):
    with pytest.raises(ValueError, match=msg):
        locked.build(FIELDS, TEXT, titles={**BRAIN, **patch})


@pytest.mark.parametrize("cover, expect", [
    ("did you never report", "DID YOU NEVER REPORT"),            # Boyd's exact words
    ("8 months", "8 MONTHS"),                                    # the sentence
])
def test_cover_text_is_boyds_line_or_the_outcome(cover, expect):
    pkg = locked.build(FIELDS, TEXT, titles={**BRAIN, "cover_text": cover})
    assert pkg["short_cover_text"] == expect
    locked.validate(pkg)


@pytest.mark.parametrize("cover, msg", [
    ("he skipped every single check in", "1-5 words"),
    ("GOLDFISH PARADE BANANAS", "no word from the hearing"),
])
def test_cover_text_rejects_invented_or_long(cover, msg):
    with pytest.raises(ValueError, match=msg):
        locked.build(FIELDS, TEXT, titles={**BRAIN, "cover_text": cover})


# --- stranger click check (Nathan 2026-09-28: "idek who would click on that") ---

def _clicks(**scores):
    base = {k: {"score": 8, "reason": "ok"} for k in ("A", "B", "C", "cover")}
    for k, v in scores.items():
        base[k] = {"score": v, "reason": "random detail"}
    return base


def test_low_click_score_triggers_a_rewrite_told_why(tmp_path):
    better = {**BRAIN, "C": "Judge Boyd SNAPS at Man Who Never Once Checked In"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(side_effect=[BRAIN, better]),
                               packaging_click_check=Mock(side_effect=[_clicks(C=3), _clicks()]))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_titles.call_count == 2
    assert "C scored 3" in analyzer.packaging_titles.call_args_list[1].args[1]
    assert pkg["brain_titles"]["C"] == better["C"] and pkg["click_check"]["weak"] == []
    seen = analyzer.packaging_click_check.call_args_list[0].args[0]
    assert "transcript" not in json.dumps(seen) and set(seen) == {"A", "B", "C", "cover"}


def test_still_weak_after_three_tries_keeps_the_best_and_flags_it(tmp_path):
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(return_value=BRAIN),
                               packaging_click_check=Mock(side_effect=[_clicks(C=2), _clicks(C=4), _clicks(C=3)]))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_titles.call_count == 3
    assert pkg["click_check"]["weak"] == ["C"] and pkg["click_check"]["scores"]["C"]["score"] == 4
    locked.validate(pkg)


def test_style_rules_yield_to_a_named_override_but_facts_never_do():
    long_b = "Judge Boyd Sends the Man Who Never Once Reported to State Jail for EIGHT MONTHS Straight"
    with pytest.raises(ValueError, match="15-70"):
        locked.build(FIELDS, TEXT, titles={**BRAIN, "B": long_b})
    pkg = locked.build(FIELDS, TEXT, titles={**BRAIN, "B": long_b,
                                             "overrides": ["title_length: the full story reads better"]})
    assert pkg["packaging_pairs"][1]["title"] == long_b
    locked.validate(pkg)
    with pytest.raises(ValueError, match="uses a name"):         # facts/names are never overridable
        locked.build(FIELDS, TEXT, titles={**BRAIN, "A": "Judge Boyd Grills Rodriguez About Reporting",
                                           "overrides": ["title_length: x", "names: x"]},
                     forbidden=("Rodriguez",))
    with pytest.raises(ValueError, match="at most 100"):
        locked.build(FIELDS, TEXT, titles={**BRAIN, "C": "x" * 101, "overrides": ["title_length: x"]})


# --- one plan: the titles and covers sell the story the Short tells ----------

WITH_RULING = {"viewer_question": "why did he stop reporting?", "hook_line": "Why did you never report?",
               "payoff_line": "I sentence you to eight months in state jail.",
               "shown": "Why did you never report? I sentence you to eight months in state jail."}
NO_RULING = {"viewer_question": "why did he stop reporting?", "hook_line": "Why did you never report?",
             "payoff_line": "Why did you never report?", "shown": "Why did you never report?"}


@pytest.mark.parametrize("cover, shown, ok", [
    ("EIGHT MONTHS", WITH_RULING["shown"], True),
    ("8 MONTHS IN JAIL", WITH_RULING["shown"], True),             # digits = spoken words
    ("DID YOU NEVER REPORT", NO_RULING["shown"], True),            # Boyd's line the Short shows
    ("8 MONTHS IN JAIL", NO_RULING["shown"], False),               # the ruling the Short never shows
    ("8 MONTHS IN PRISON", WITH_RULING["shown"], False),           # she said jail
    ("PROBATION REVOKED", NO_RULING["shown"], False),
])
def test_angle_miss_needs_the_covers_claim_in_the_short(cover, shown, ok):
    assert (locked.angle_miss(cover, shown) == "") is ok


def test_titles_are_written_from_the_shorts_story(tmp_path):
    case = {"start_s": 0, "end_s": 100, "banger": {"quote": "finder pick"}}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(return_value=BRAIN))
    pkg = locked.produce(analyzer, _transcript(), case, "k", tmp_path, WITH_RULING)
    context = analyzer.packaging_titles.call_args.args[0]
    assert context["short_story"] == {k: WITH_RULING[k] for k in ("viewer_question", "hook_line", "payoff_line")}
    assert "best_moment" not in context and "shown" not in context["short_story"]
    assert pkg["angle_match"]["ok"] and pkg["short_story"]["payoff_line"] == WITH_RULING["payoff_line"]
    locked.validate(pkg)
    # a different Short is a different story: the cached titles are not reused
    locked.produce(analyzer, _transcript(), case, "k", tmp_path, NO_RULING)
    assert analyzer.packaging_titles.call_count >= 2
    # negative control: no Short, the finder's pick stands in and nothing is checked
    fresh = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS), packaging_titles=Mock(return_value=BRAIN))
    (tmp_path / "x").mkdir()
    plain = locked.produce(fresh, _transcript(), case, "k", tmp_path / "x")
    assert fresh.packaging_titles.call_args.args[0]["best_moment"] == {"quote": "finder pick"}
    assert "angle_match" not in plain


def test_a_cover_the_short_never_shows_is_sent_back_then_held(tmp_path):
    ruling = {**BRAIN, "cover_text": "8 months"}
    line = {**BRAIN, "cover_text": "did you never report"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(side_effect=[ruling, line]))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path, NO_RULING)
    assert "never shows" in analyzer.packaging_titles.call_args_list[1].args[1]
    assert pkg["short_cover_text"] == "DID YOU NEVER REPORT" and pkg["angle_match"]["ok"]
    # the brain keeps selling the ruling: the copy is kept and flagged, not lost
    stubborn = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS), packaging_titles=Mock(return_value=ruling))
    (tmp_path / "s").mkdir()
    held = locked.produce(stubborn, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path / "s", NO_RULING)
    assert stubborn.packaging_titles.call_count == 3
    assert held["angle_match"]["ok"] is False and "8 month" in held["angle_match"]["detail"]
    locked.validate(held)
