import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from boydclips import locked_packaging as locked
from boydclips.transcribe import Transcript, Word

# 2026-09-29: locked_packaging now writes only the SHORT's title and cover words
# (the long-form A/B/C route - validate(), the locked layouts, readiness and
# upload on those pairs - is archived: archive/2026-09-29-old-packaging/). The
# brain still writes an A/B/C title set the Short's title is picked from, so the
# build/check tests below stay; _rebuilt_pairs replaces the archived validate()
# as the "the saved copy rebuilds exactly" assertion.


def _rebuilt_pairs(pkg: dict) -> dict:
    expected = locked.build(pkg["fields"], pkg["source_transcript"], titles=pkg.get("brain_titles"),
                            forbidden=tuple((pkg.get("title_guard") or {}).get("forbidden_terms") or ()))
    for key in ("packaging_pairs", "short_title", "short_cover_text", "claim_evidence"):
        assert pkg[key] == expected[key], key
    return {p["label"]: p for p in expected["packaging_pairs"]}


TEXT = "Why did you never report? I revoke your probation. I sentence you to eight months in state jail."
FIELDS = {"violation": "never reporting", "outcome": "eight months", "hook_line": "Why did you never report?"}


def test_three_source_concepts_have_distinct_copy_and_case_evidence():
    pkg = locked.build(FIELDS, TEXT)
    pairs = _rebuilt_pairs(pkg)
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
    # 2026-10-20: an over-long hook is trimmed (warned), then the trimmed text must still be a transcript excerpt
    with pytest.raises(ValueError,match='not a transcript excerpt'):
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


@pytest.mark.usefixtures("source_selection_passes")
def test_produce_keeps_only_the_shorts_copy(tmp_path, monkeypatch):
    """The pipeline keeps the Short's title/cover and drops the old A/B/C pairs."""
    from test_vertical_source import _harness, _case, _docket
    pipe = _harness(tmp_path, monkeypatch, [], {}, vertical="ok")
    result = pipe.produce(_docket(), {**_case(), "packaging_pairs": [{"label": "B", "title": "Movie joke"}]})
    package = result["package"]
    assert package["packaging_mode"] == locked.VERSION and package["short_title"]
    for old in ("packaging_pairs", "recommended_pair", "longform_title", "upload_policy", "thumbnail_quote"):
        assert old not in package


# --- brain-written titles (2026-09-28: replace the fixed templates) ---------

BRAIN = {"A": "Man Who Never Reported to Probation Gets Grilled by Judge Boyd",
         "B": "He Never Reported, So Judge Boyd Revoked Him for EIGHT MONTHS",
         "C": "Probationer Who Skipped Every Check-In Makes Judge Boyd SNAP"}


def test_brain_titles_replace_templates_and_validate():
    pkg = locked.build(FIELDS, TEXT, titles=BRAIN, forbidden=("Rodriguez",))
    pairs = _rebuilt_pairs(pkg)
    assert [pairs[k]["title"] for k in "ABC"] == [BRAIN[k] for k in "ABC"]
    assert pkg["longform_title"] == BRAIN[pkg["recommended_pair"]]


@pytest.mark.parametrize("patch, msg", [
    ({"A": "Rodriguez Gets Grilled by Judge Boyd About Never Reporting"}, "uses a name"),
    # a time nobody said, or one presented as the sentence that the court did not order, is still refused
    ({"B": "He Never Reported, So Judge Boyd Gave Him 3 Years in Prison"}, "did not order"),
    ({"B": "He Never Reported for 9 Years, and Judge Boyd Revoked Him"}, "nobody said"),
    ({"C": "x" * 71}, "chars"),
    ({"C": BRAIN["A"]}, "must differ"),
    ({"A": "MAN WHO NEVER REPORTED GETS GRILLED"}, "ALL-CAPS"),
])
def test_brain_titles_rejected_when_they_break_rules(patch, msg):
    with pytest.raises(ValueError, match=msg):
        locked.build(FIELDS, TEXT, titles={**BRAIN, **patch}, forbidden=("Rodriguez",))


def test_title_b_need_not_state_the_sentence():
    """2026-10-12 creative-restrictions repair: B was refused unless it carried the court's duration. It may now say
    anything true; only a time that was not ordered or said is refused (the cases above)."""
    plain = {**BRAIN, "B": "He Never Reported, So Judge Boyd Revoked His Probation"}
    pkg = locked.build(FIELDS, TEXT, titles=plain)
    assert pkg["brain_titles"]["B"] == plain["B"]
    _rebuilt_pairs(pkg)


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
    ok = {**BRAIN, "B": "He Never Reported, So Judge Boyd Revoked Him for 8 Months"}
    assert locked.build(FIELDS, TEXT, titles=ok)["brain_titles"]["B"].endswith("8 Months")


def _transcript():
    words = [Word(t=float(i), w=w) for i, w in enumerate(TEXT.split())]
    return SimpleNamespace(words=words)


def test_produce_asks_brain_retries_once_and_caches(tmp_path):
    case = {"start_s": 0, "end_s": 100, "defendant_name": "State of Texas v. Juan Rodriguez"}
    bad = {**BRAIN, "A": "Rodriguez Gets Grilled by Judge Boyd"}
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
    bad = {**BRAIN, "B": "He Never Reported for 9 Years, and Judge Boyd Revoked Him"}     # a time nobody said
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(return_value=bad))
    with pytest.raises(ValueError, match="failed the title rules three times"):
        locked.produce(analyzer, _transcript(), case, "k", tmp_path)


def test_a_title_without_the_sentence_no_longer_triggers_a_writer_retry(tmp_path):
    """The removed 'title B must state the sentence' rule used to send the writer back; now one call is enough."""
    plain = {**BRAIN, "B": "He Never Reported, So Judge Boyd Revoked His Probation"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS), packaging_titles=Mock(return_value=plain))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_titles.call_count == 1 and pkg["brain_titles"]["B"] == plain["B"]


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
    pairs = _rebuilt_pairs(locked.build(FIELDS, TEXT, titles=copy))
    assert pairs["B"]["thumbnail_text"] == "8 MONTHS IN JAIL"
    assert pairs["C"]["thumbnail_text"] == "NEVER REPORTED"


@pytest.mark.parametrize("patch, msg", [
    ({"B_thumb": "Motion to revoke granted"}, "jargon"),
    ({"B_thumb": "3 years in prison"}, "did not order"),       # a sentence the court did not order stays refused
    ({"C_banner": "ASSAULT FAMILY HOUSEHOLD MEMBER"}, "2-5 words"),
    ({"C_banner": "stole a truck"}, "no word from the hearing"),
])
def test_brain_thumb_text_rules(patch, msg):
    with pytest.raises(ValueError, match=msg):
        locked.build(FIELDS, TEXT, titles={**BRAIN, **patch})


def test_b_thumb_need_not_state_the_sentence():
    pkg = locked.build(FIELDS, TEXT, titles={**BRAIN, "B_thumb": "Probation revoked"})
    assert pkg["packaging_pairs"][1]["thumbnail_text"] == "PROBATION REVOKED"
    assert "court ordered" not in pkg["recommendation_reason"]          # the reason does not claim a stated sentence
    _rebuilt_pairs(pkg)


@pytest.mark.parametrize("cover, expect", [
    ("did you never report", "DID YOU NEVER REPORT"),            # Boyd's exact words
    ("8 months", "8 MONTHS"),                                    # the sentence
])
def test_cover_text_is_boyds_line_or_the_outcome(cover, expect):
    pkg = locked.build(FIELDS, TEXT, titles={**BRAIN, "cover_text": cover})
    assert pkg["short_cover_text"] == expect
    _rebuilt_pairs(pkg)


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


def test_low_click_score_is_advice_not_an_automatic_rewrite(tmp_path):
    better = {**BRAIN, "C": "Man Who Never Once Checked In Makes Judge Boyd SNAP"}
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(side_effect=[BRAIN, better]),
                               packaging_click_check=Mock(side_effect=[_clicks(C=3), _clicks()]))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_titles.call_count == 1
    assert pkg["brain_titles"]["C"] == BRAIN["C"] and pkg["click_check"]["weak"] == ["C"]
    seen = analyzer.packaging_click_check.call_args_list[0].args[0]
    assert "transcript" not in json.dumps(seen) and set(seen) == {"A", "B", "C", "cover"}


def test_weak_copy_is_flagged_without_spending_three_rounds(tmp_path):
    analyzer = SimpleNamespace(packaging_fields=Mock(return_value=FIELDS),
                               packaging_titles=Mock(return_value=BRAIN),
                               packaging_click_check=Mock(side_effect=[_clicks(C=2), _clicks(C=4), _clicks(C=3)]))
    pkg = locked.produce(analyzer, _transcript(), {"start_s": 0, "end_s": 100}, "k", tmp_path)
    assert analyzer.packaging_titles.call_count == 1
    assert pkg["click_check"]["weak"] == ["C"] and pkg["click_check"]["scores"]["C"]["score"] == 2
    _rebuilt_pairs(pkg)


def test_style_rules_yield_to_a_named_override_but_facts_never_do():
    long_b = "The Man Who Never Once Reported Gets Sent to State Jail for EIGHT MONTHS Straight"
    with pytest.raises(ValueError, match="15-70"):
        locked.build(FIELDS, TEXT, titles={**BRAIN, "B": long_b})
    pkg = locked.build(FIELDS, TEXT, titles={**BRAIN, "B": long_b,
                                             "overrides": ["title_length: the full story reads better"]})
    assert pkg["packaging_pairs"][1]["title"] == long_b
    _rebuilt_pairs(pkg)
    with pytest.raises(ValueError, match="uses a name"):         # facts/names are never overridable
        locked.build(FIELDS, TEXT, titles={**BRAIN, "A": "Rodriguez Gets Grilled by Judge Boyd About Reporting",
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
    _rebuilt_pairs(pkg)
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
    _rebuilt_pairs(held)



def test_a_title_that_opens_with_judge_boyd_is_advice_not_a_refusal():
    """Nathan 2026-10-01: "judge Boyd shouldn't necessarily be front of title but you could put her in tags and
    description". Made advice on 2026-10-12 (creative-restrictions repair): the title is kept and the note is recorded."""
    judge_first = {**BRAIN, "A": "Judge Boyd Had a 20-Year-Old Handcuffed in His Hearing"}
    copy = locked.check_titles(judge_first, ["8 months"])
    assert copy["titles"][0] == judge_first["A"]
    assert len(copy["advisory"]) == 1 and "title A opens with Judge Boyd" in copy["advisory"][0]
    assert locked.check_titles(BRAIN, ["8 months"])["advisory"] == []                       # control
    assert locked.build(FIELDS, TEXT, titles=judge_first)["title_advisory"] == copy["advisory"]
