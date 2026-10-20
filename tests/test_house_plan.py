"""tools/house_plan.py deterministic checks and repairs, on small synthetic plans (no brain, no renderer, no audio).

The synthetic hearing below is invented for the tests; it is not any real case.
"""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import house_plan as hp  # noqa: E402
from source_contract_fixture import historical_fixture


def mk(t0, text, label="boyd", p=0.95):
    """One sentence: each word 0.25 s long, 0.05 s apart."""
    return [{"t": round(t0 + i * 0.3, 3), "e": round(t0 + i * 0.3 + 0.25, 3), "w": w, "p": p, "label": label}
            for i, w in enumerate(text.split())]


WORDS = (mk(20.0, "Your charge is driving while intoxicated, third offense.")
         + mk(25.0, "That's a third degree felony.")
         + mk(28.0, "Range of punishment is two to ten years in prison.")
         + mk(40.0, "The state recommends five years probation and a two thousand dollar fine.")
         + mk(60.0, "Did you drink before court today?")
         + mk(63.0, "Yes, two beers this morning.", "defendant")
         + mk(100.0, "An ignition interlock blocks the car if you have been drinking.")
         + mk(150.0, "This is why you're going in custody.")
         + mk(152.5, "You are extremely high today.")
         + mk(170.0, "Marcus Delgado was the passenger.", "defendant"))
SPEAKERS = [{"t": x["t"], "label": x["label"]} for x in WORDS]


def good_intro():
    return {
        "date": "JUNE 3, 2025", "name": "", "name_verified": False,
        "vo_script": ("A man is charged with driving while intoxicated again. The state offers five years of "
                      "probation and a two thousand dollar fine. But he admits drinking two beers before court "
                      "this morning. Judge Boyd could reject the offer, leaving him facing up to ten years in prison."),
        "beats": {"freeze": "man", "desk": "charged", "paper": "offers", "card": "prison"},
        "file_lines": [[None, "187TH DISTRICT COURT"], [None, "BEXAR COUNTY, TEXAS"], [None, "HEARING: JUNE 3, 2025"],
                       [None, "CHARGE:  DRIVING WHILE INTOXICATED,"], [None, "         THIRD OFFENSE"],
                       ["lvl", "LEVEL:   THIRD DEGREE FELONY"], [None, "RANGE:   2 - 10 YEARS"],
                       [None, "BEFORE:  JUDGE STEPHANIE BOYD"]],
        "circle": "lvl", "paper_title": "PLEA BARGAIN",
        "paper_lines": [[None, "AS READ IN COURT:"], ["z1", '"The state recommends five'], ["z2", ' years probation..."'],
                        ["c1", '"...and a two thousand'], ["c2", ' dollar fine."']],
        "note": "5 yrs prob.\n$2,000 fine", "card": ["IF THE JUDGE REJECTS THE DEAL", "UP TO 10 YEARS", "IN PRISON"],
        "bg_span": [60.0, 90.0], "still_def": 63.0, "still_boyd": 61.0,
        "sources": [{"fact": "driving while intoxicated, third offense", "a": 20.0, "b": 23.0},
                    {"fact": "third degree felony", "a": 25.0, "b": 27.0},
                    {"fact": "two to ten years in prison", "a": 28.0, "b": 31.5},
                    {"fact": "five years probation and a two thousand dollar fine", "a": 40.0, "b": 44.0},
                    {"fact": "two beers this morning", "a": 63.0, "b": 65.0}],
    }


def base_plan(**kw):
    p = {"case": "TEST:1", "source": "work/test.mp4", "offset": 0.0, "speakers_words": "x.json",
         "tiles": {"boyd": [650, 183, 587, 330], "defendant": [8, 230, 480, 270]},
         "span": [10.0, 200.0], "edit": [15.0, 180.0], "cold_open": [150.0, 154.0], "react": [], "two_shots": [],
         "pages": [], "overlays": [], "caption_fixes": [], "names_masked": {}, "word_fixes": {}, "intro": good_intro()}
    p.update(kw)
    p["legacy_source_evidence"] = historical_fixture(p)
    return p


def pop(at, term="IGNITION INTERLOCK", said=None, dur=4.0):
    return {"kind": "popup", "at": at, "dur": dur, "said_at": said if said is not None else at - 1,
            "payload": [term, "A device that stops the car", "from starting after drinking."]}


# ------------------------------------------------------------------ times, edit, cold open

def test_edit_clamped_to_span_and_never_mid_word():
    plan = base_plan(edit=[5.0, 20.1])                   # before the span; ends inside "Your" (20.0-20.25)
    n = hp.Notes()
    hp.snap_edit(plan, WORDS, n)
    assert plan["edit"][0] == 10.0 and plan["edit"][1] == pytest.approx(20.55)
    assert any("under 30 s" in b for b in n.blockers)


def test_edit_end_snaps_once_and_does_not_walk_through_a_word_run():
    # 2026-10-08 games: the end moved into "with", then into each following word, 4310 -> 4325.
    run = [{"t": 99.7, "e": 102.0, "w": "with"}, {"t": 101.9, "e": 104.0, "w": "regards"},
           {"t": 103.9, "e": 106.0, "w": "to"}]
    plan = base_plan(edit=[60.0, 100.0])
    plan["span"] = [0.0, 200.0]
    hp.snap_edit(plan, run, hp.Notes())
    assert plan["edit"][1] == pytest.approx(102.3)


def test_cold_open_too_long_is_cut_at_a_sentence_end():
    plan = base_plan(cold_open=[150.0, 172.0])
    n = hp.Notes()
    hp.fix_cold_open(plan, WORDS, n)
    c0, c1 = plan["cold_open"]
    assert 3.0 <= c1 - c0 <= 10.0
    assert c1 == pytest.approx(153.95 + 0.2)             # after "today." - not into the next sentence
    assert not n.blockers


def test_cold_open_too_short_runs_to_the_next_sentence_end():
    plan = base_plan(cold_open=[150.0, 151.0])
    n = hp.Notes()
    hp.fix_cold_open(plan, WORDS, n)
    c0, c1 = plan["cold_open"]
    assert c0 == pytest.approx(149.9) and c1 == pytest.approx(154.15)
    assert 3.0 <= c1 - c0 <= 10.0


def test_cold_open_outside_the_edit_is_blocked():
    plan = base_plan(cold_open=[185.0, 190.0])           # the finisher cuts the cold open from the edited body
    n = hp.Notes()
    hp.fix_cold_open(plan, WORDS, n)
    assert any("cold_open" in b for b in n.blockers)


def test_ranges_clipped_to_edit_and_react_ends_when_the_defendant_leaves():
    plan = base_plan(react=[[5.0, 30.0, "early"], [160.0, 175.0, "late"]], defendant_leaves=165.0,
                     pages=[{"on": 30.0, "off": 190.0, "spans": [[40.0, 44.0], [185.0, 195.0]], "title": "PLEA"}])
    n = hp.Notes()
    hp.fix_ranges(plan, n)
    assert plan["react"][0][:2] == [15.0, 30.0]
    assert plan["react"][1][:2] == [160.0, 166.0]
    assert plan["pages"][0]["spans"] == [[40.0, 44.0]] and plan["pages"][0]["off"] == 180.0


# ------------------------------------------------------------------ overlays vs pages / edit / brackets

def test_overlay_outside_edit_dropped_and_overlong_one_shortened():
    plan = base_plan(overlays=[pop(12.0), pop(178.0)])
    plan["edit"] = [15.0, 181.0]
    n = hp.Notes()
    hp.fix_overlay_times(plan, n)
    assert len(plan["overlays"]) == 1 and plan["overlays"][0]["dur"] == pytest.approx(3.0)
    assert any("outside the edit" in d for d in n.dropped)


def test_popup_never_within_0_6_s_of_a_page():
    page = {"on": 40.0, "off": 44.0, "spans": [[40.0, 44.0]], "title": "PLEA BARGAIN"}
    plan = base_plan(pages=[page], overlays=[pop(43.0, said=42.0)])
    n = hp.Notes()
    hp.fix_overlay_times(plan, n)
    o = plan["overlays"][0]
    assert o["at"] >= 44.0 + hp.PAGE_PAD
    assert not hp.in_page(plan, o["at"], o["at"] + o["dur"])
    far = base_plan(pages=[page], overlays=[pop(41.0, said=20.0)])      # said long before: nowhere honest to go
    n2 = hp.Notes()
    hp.fix_overlay_times(far, n2)
    assert far["overlays"] == [] and any("report page" in d for d in n2.dropped)


def test_brackets_stay_in_the_two_shot_but_need_the_defendant_visible():
    br = {"kind": "brackets", "at": 63.0, "dur": 3.0, "said_at": 63.0, "payload": ["defendant", "TWO BEERS"]}
    plan = base_plan(overlays=[copy.deepcopy(br)])
    n = hp.Notes()
    hp.fix_brackets(plan, n)
    assert plan["react"] == [] and plan["overlays"] == [br]
    shot = base_plan(overlays=[copy.deepcopy(br)], two_shots=[[60.0, 70.0, "exchange"]])
    hp.fix_brackets(shot, hp.Notes())
    assert shot["overlays"] == [br] and shot["react"] == []
    cam = base_plan(overlays=[copy.deepcopy(br)], fullcam=[62.0, 70.0])
    hp.fix_brackets(cam, hp.Notes())
    assert cam["overlays"] == []
    page = base_plan(overlays=[copy.deepcopy(br)],
                     pages=[{"on": 62.0, "off": 67.0, "spans": [[62.0, 67.0]], "title": "X"}])
    hp.fix_brackets(page, hp.Notes())
    assert page["overlays"] == []
    # Historical explicitly selected speaker-shot plans retain their full-screen safety branch.
    legacy = base_plan(overlays=[copy.deepcopy(br)], shot_default="speaker")
    hp.fix_brackets(legacy, hp.Notes())
    assert legacy["react"] and legacy["react"][0][0] <= 62.7 and legacy["react"][0][1] >= 66.3


def test_placement_candidates_step_later_then_shorter_and_skip_pages():
    plan = base_plan()
    o = pop(50.0)
    c = hp.placement_candidates(o, plan)
    assert c[0] == (50.5, 4.0) and c[7] == (54.0, 4.0) and (50.0, 2.5) in c and len(c) == 17
    plan["pages"] = [{"on": 52.0, "off": 55.0, "spans": [[52.0, 55.0]], "title": "X"}]
    assert hp.placement_candidates(o, plan) == []
    br = {"kind": "brackets", "at": 63.0, "dur": 3.0, "payload": ["defendant", "X"]}
    # Current two-shot brackets can stay on the person's half without a separate react range.
    both = hp.placement_candidates(br, base_plan(react=[[62.0, 67.0, ""]]))
    assert len(both) == 17 and both[0] == (63.5, 3.0) and (67.0, 3.0) in both
    # Historical speaker-shot brackets still stay 0.3 s inside their explicit react range.
    assert hp.placement_candidates(br, base_plan(react=[[62.0, 67.0, ""]], shot_default="speaker")) == \
        [(63.5, 3.0), (63.0, 2.5), (63.5, 2.5), (64.0, 2.5)]


# ------------------------------------------------------------------ renderer output parsing

PLAN_STDOUT = """placed tag      JUDGE STEPHANIE BOYD             beside-L-low (393, 783, 932, 889) at    6.2s
placed brackets TWO BEERS                        beside-R     (1113, 138, 1462, 222) at   90.4s
PLACEMENT FAIL (dropped): popup ('IGNITION INTERLOCK', 'A device that stops the car')
PLACEMENT FAIL (dropped): banner ("HE'S IN CUSTODY",)
273.0 s, 18 segments, 23 shots, two-shots: 8
  boyd         0.0s    2.3s  src 7553.4
"""


def test_parse_plan_output_and_match_each_overlay():
    res = hp.parse_plan_output(PLAN_STDOUT)
    assert res["dur"] == 273.0 and len(res["placed"]) == 2 and len(res["fails"]) == 2
    ovs = [{"kind": "tag", "at": None, "dur": 3.4, "payload": list(hp.BOYD_TAG)},
           {"kind": "brackets", "at": 63.0, "dur": 3.0, "payload": ["defendant", "TWO BEERS"]},
           pop(100.0),
           {"kind": "banner", "at": 160.0, "dur": 4.0, "payload": ["HE'S IN CUSTODY"]},
           {"kind": "tag", "at": None, "dur": 3.0, "payload": ["defendant", "THE DEFENDANT", "DWI"]}]
    st = [s["status"] for s in hp.match_placements(ovs, res)]
    assert st == ["placed", "placed", "fail", "fail", "missing"]


# ------------------------------------------------------------------ intro

def test_good_intro_passes_every_intro_check():
    plan = base_plan()
    n = hp.Notes()
    hp.check_beats(plan["intro"], n)
    hp.check_intro_layout(plan["intro"], n)
    hp.check_intro_sources(plan["intro"], WORDS, plan, n)
    assert n.blockers == []
    assert all(r[3] for r in plan["intro"]["_source_check"])


def test_beats_word_must_occur_exactly_once():
    it = good_intro()
    it["beats"]["card"] = "fine"                     # "fine." -> stripped "fine": exactly once, fine
    n = hp.Notes()
    hp.check_beats(it, n)
    assert n.blockers == []
    it["beats"]["card"] = "cocaine"                  # not in the narration
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("occurs 0 times" in b for b in n.blockers)
    it["beats"]["card"] = "years"                    # twice
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("occurs 2 times" in b for b in n.blockers)


def test_beats_letters_only_order_and_no_question_mark():
    it = good_intro()
    it["beats"]["card"] = "$2,000"
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("plain word of letters" in b for b in n.blockers)
    it = good_intro()
    it["beats"]["desk"], it["beats"]["paper"] = "offers", "charged"
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("order" in b for b in n.blockers)
    it = good_intro()
    it["vo_script"] = it["vo_script"].replace("in prison.", "in prison?")
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("'prison?'" in b for b in n.blockers)


def test_an_older_plans_highlight_beats_are_ignored():
    it = good_intro()
    it["beats"].update(hl1="probation", hl2="nowhere")      # hl1 / hl2 are no longer narration beats
    n = hp.Notes()
    hp.check_beats(it, n)
    assert n.blockers == []


def test_second_quote_and_note_are_optional():
    it = good_intro()
    it["paper_lines"] = [["z1", '"The state recommends five'], ["z2", ' years probation..."']]
    it["note"] = ""
    n = hp.Notes()
    hp.check_intro_layout(it, n)
    assert n.blockers == []
    it["paper_lines"] = [[None, "AS READ IN COURT:"]]
    hp.check_intro_layout(it, n)
    assert any("'z1'" in b for b in n.blockers)
    it = good_intro()
    it.pop("note")
    plan = base_plan(intro=it)
    assert hp.run_checks(plan, WORDS, set()).blockers == []


def test_vo_script_length_is_checked():
    it = good_intro()
    it["vo_script"] = "A man stands before Judge Stephanie Boyd, charged. The state offers probation, a dollar fine. Prison."
    it["beats"]["paper"] = "offers"
    n = hp.Notes()
    hp.check_beats(it, n)
    assert any("feels short" in w_ for w_ in n.warnings)


def test_intro_fact_needs_matching_words_at_its_time():
    plan = base_plan()
    plan["intro"]["sources"][2] = {"fact": "two to ten years in prison", "a": 60.0, "b": 62.0}   # wrong time
    n = hp.Notes()
    hp.check_intro_sources(plan["intro"], WORDS, plan, n)
    assert any("two to ten years" in b for b in n.blockers)


def test_every_number_on_the_intro_must_be_said_in_a_cited_window():
    plan = base_plan()
    plan["intro"]["card"] = ["HE COULD FACE", "UP TO 20 YEARS", "IN PRISON"]    # 20 is never said
    n = hp.Notes()
    hp.check_intro_sources(plan["intro"], WORDS, plan, n)
    assert any("number 20" in b for b in n.blockers)
    ok = base_plan()
    ok["intro"]["vo_script"] += " No one else is charged."           # a lone "one" is not a number
    n2 = hp.Notes()
    hp.check_intro_sources(ok["intro"], WORDS, ok, n2)
    assert not any("number 1 " in b for b in n2.blockers)


def test_record_quote_must_be_in_the_transcript_and_source_inside_span():
    plan = base_plan()
    plan["intro"]["paper_lines"][3] = ["c1", '"...and ninety days of jail']
    plan["intro"]["sources"].append({"fact": "prior conviction", "a": 500.0, "b": 510.0})
    n = hp.Notes()
    hp.check_intro_sources(plan["intro"], WORDS, plan, n)
    assert any("reads as a quote" in b for b in n.blockers)
    assert any("outside the transcribed span" in b for b in n.blockers)


def test_intro_layout_circle_key_and_widths():
    it = good_intro()
    it["circle"] = "chg"
    it["card"] = ["HE COULD FACE", "UP TO 10 YEARS IN THE STATE PRISON SYSTEM", "X"]
    n = hp.Notes()
    hp.check_intro_layout(it, n)
    assert any("circle" in b for b in n.blockers)
    if hp.text_w("anton", 230, "X") is not None:
        assert any("slam card" in b for b in n.blockers)


# ------------------------------------------------------------------ names, profanity, facts

def test_names_masked_split_variants_and_boyd_kept():
    plan = base_plan(names_masked={"Marcus Delgado": "[passenger]", "Boyd": ""})
    words = WORDS + mk(175.0, "Delgado's car was towed.")
    n = hp.Notes()
    hp.normalise_names(plan, words, n)
    nm = plan["names_masked"]
    assert nm["Marcus"] == "[passenger]" and nm["Delgado"] == "" and "Boyd" not in nm
    assert nm["Delgado's"] == ""


def test_no_name_on_screen():
    plan = base_plan(names_masked={"Marcus": "[passenger]", "Delgado": ""})
    plan["overlays"] = [{"kind": "banner", "at": 170.0, "dur": 4.0, "payload": ["DELGADO WAS DRIVING"]},
                        {"kind": "tag", "at": None, "dur": 3.4, "payload": list(hp.BOYD_TAG)}]
    plan["intro"]["note"] = "Marcus drove"
    n = hp.Notes()
    hp.check_names(plan, hp.name_terms(plan, {"smith"}), n)
    assert [o["kind"] for o in plan["overlays"]] == ["tag"]           # Judge Boyd's own tag stays
    assert any("Marcus drove" in b for b in n.blockers)


def test_profanity_censored_in_text_and_captions():
    plan = base_plan(overlays=[{"kind": "banner", "at": 150.0, "dur": 4.0, "payload": ["what the fuck"]}],
                     caption_fixes=[[150.0, 152.0, "This is bullshit."]])
    words = WORDS + mk(160.0, "That's fucking ridiculous.")
    n = hp.Notes()
    hp.censor_plan(plan, words, n)
    hp.fix_overlay_text(plan, n)
    assert plan["overlays"][0]["payload"] == ["WHAT THE F***"]
    assert plan["caption_fixes"][0][2] == "This is bulls***."
    assert plan["word_fixes"]["fucking"] == "f***ing"


def test_overlay_must_be_said_near_its_time():
    plan = base_plan(overlays=[pop(102.0, said=101.0), pop(62.0, term="HABITUAL OFFENDER", said=61.0)])
    n = hp.Notes()
    hp.check_overlay_facts(plan, WORDS, n)
    assert [o["payload"][0] for o in plan["overlays"]] == ["IGNITION INTERLOCK"]
    assert any("HABITUAL OFFENDER" in d for d in n.dropped)


def test_long_tag_line_is_blocked_never_truncated():
    tag = {"kind": "tag", "at": None, "dur": 3.0,
           "payload": ["defendant", "THE DEFENDANT", "CHARGED WITH DRIVING WHILE INTOXICATED, THIRD OFFENSE"]}
    plan = base_plan(overlays=[tag])
    n = hp.Notes()
    hp.fix_overlay_text(plan, n)
    assert plan["overlays"][0]["payload"][2] == "CHARGED WITH DRIVING WHILE INTOXICATED, THIRD OFFENSE"
    assert any("defendant_tag_line" in b for b in n.blockers)


def test_popup_definition_rewrapped_or_dropped():
    long = {"kind": "popup", "at": 101.0, "dur": 4.0, "said_at": 100.0,
            "payload": ["ignition interlock", "A breath test wired into the car's ignition", "that locks it."]}
    plan = base_plan(overlays=[long])
    n = hp.Notes()
    hp.fix_overlay_text(plan, n)
    p = plan["overlays"][0]["payload"]
    assert p[0] == "IGNITION INTERLOCK" and len(p[1]) <= 38 and len(p[2]) <= 38
    assert f"{p[1]} {p[2]}" == "A breath test wired into the car's ignition that locks it."


# ------------------------------------------------------------------ captions

def test_numbers_normalise_for_fact_matching():
    assert hp.numbers_in("an eight hundred dollar fine") == {"800"}
    assert hp.numbers_in("$800 fine") == {"800"}
    assert hp.numbers_in("twenty-four hours ago") == {"24"}
    assert hp.numbers_in("no one else", lone_one=False) == set()
    # large-v3 writes "$10,000" as two tokens "$10" ",000" (seen on the first real run): still one number
    assert hp.numbers_in("up to a $10 ,000 fine") == {"10000"} == hp.numbers_in("FINE: UP TO $10,000")
    ok, shared = hp.said_near(WORDS, "UP TO 10 YEARS", 30.0)
    assert ok and "10" in shared


def test_word_fix_key_loses_the_low_confidence_mark_and_lists_every_hit():
    words = WORDS + mk(90.0, "I just got out on ball.", "defendant") + mk(95.0, "The ball was set.")
    plan = base_plan(word_fixes={"ball.(?)": "bond.", "pickle": "x", "ball.": "bond."})
    n = hp.Notes()
    hp.check_word_fixes(plan, words, set(), n)
    assert plan["word_fixes"] == {"ball.": "bond."}
    assert any("not in the transcript" in d for d in n.dropped)
    one = base_plan(word_fixes={"ball.": "bond."})
    n2 = hp.Notes()
    hp.check_word_fixes(one, words, set(), n2)                 # "ball." occurs once: nothing to warn about
    assert not n2.warnings
    many = base_plan(word_fixes={"The": "Thee"})
    n3 = hp.Notes()
    hp.check_word_fixes(many, words, set(), n3)
    assert any("rewrites" in w for w in n3.warnings)


def test_caption_model_lines_and_fixes():
    long = mk(120.0, "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                     "sixteen seventeen eighteen nineteen twenty.")
    words = WORDS + long
    plan = base_plan(names_masked={"Marcus": "[passenger]", "Delgado": ""})
    cap = hp.caption_model(plan, words, SPEAKERS)
    long_lines = [ln for ln in cap["lines"] if 120.0 <= ln["a"] < 127.0]
    assert len(long_lines) == 3 and all(len(ln["words"]) <= 8 for ln in long_lines)
    assert " ".join(ln["text"] for ln in long_lines).split() == [w.capitalize() if i == 0 else w for i, w in
                                                                  enumerate(x["w"] for x in long)]
    assert any(ln["text"] == "Was the passenger." for ln in cap["lines"])   # masked names are left out (Nathan 2026-10-12)
    plan["caption_fixes"] = [[63.0, 64.5, "Yes, two beers this morning, Your Honor."]]
    cap2 = hp.caption_model(plan, words, SPEAKERS)
    assert any("Your Honor." in ln["text"] for ln in cap2["lines"])
    assert cap2["dur"] < 180.0 - 15.0                     # long silences trimmed


def test_a_title_never_ends_a_caption_sentence():
    """ "Mr." stays with the (masked) name after it; a real sentence end still breaks (the renderer's TITLES)."""
    words = mk(10.0, "Are you Mr. Delgado? Yes.") + mk(12.0, "Mr.") + mk(12.3, "Delgado,", "defendant")
    sents = [" ".join(x["w"] for x in s) for s in hp.split_sentences(words)]
    assert sents == ["Are you Mr. Delgado?", "Yes.", "Mr. Delgado,"]
    assert [" ".join(x["w"] for x in s) for s in hp.split_sentences(mk(10.0, "Call Mr. Smith. Now."))] == \
        ["Call Mr. Smith.", "Now."]


def test_suspicious_spans_find_low_confidence_and_repeats():
    words = WORDS + mk(80.0, "I was at work.", "defendant", p=0.3) + mk(85.0, "Did you drink before court today?")
    cap = hp.caption_model(base_plan(), words, SPEAKERS)
    spans = hp.suspicious_spans(cap["lines"])
    whys = " | ".join(w for s in spans for w in s["why"])
    assert "low confidence" in whys and "repeated line" in whys
    assert any(s["a"] <= 80.0 and s["b"] >= 81.0 for s in spans)


def test_caption_fixes_validated():
    plan = base_plan(names_masked={"Marcus": "[passenger]", "Delgado": ""})
    cap = hp.caption_model(plan, WORDS, SPEAKERS)
    hp.caption_prompt("case file", cap["lines"], [])      # assigns the L### ids
    ids = {ln["text"]: ln["id"] for ln in cap["lines"]}
    lid_beer = ids["Yes, two beers this morning."]
    lid_pass = ids["Was the passenger."]
    fixes = [
        {"line": lid_beer, "text": "Yes, two beers this morning.", "kind": "other", "why": "no-op"},
        {"line": lid_beer, "text": "Yes, two f***ing beers this morning.", "kind": "misheard", "why": "t"},
        {"line": lid_beer, "text": "Two beers.", "kind": "misheard", "why": "overlaps the one above"},
        {"line": lid_pass, "text": "Marcus Delgado was the passenger.", "kind": "misheard", "why": "names"},
        {"line": "L999", "text": "x", "kind": "other", "why": "no such line"},
        {"line": ids["Did you drink before court today?"], "text": "Did you drink [Tuesday]?", "kind": "other", "why": ""},
    ]
    n = hp.Notes()
    got = hp.validate_caption_fixes(fixes, cap["lines"], plan, {"marcus", "delgado"}, n, words=WORDS)
    # the name fix, once masked, equals the line already on screen: a no-op, so only the first real fix survives
    assert [g[2] for g in got] == ["Yes, two f***ing beers this morning."]
    assert any("name 'Marcus' masked" in c for c in n.changes)
    a, b = got[0][:2]
    assert all(a <= x["t"] < b for x in mk(63.0, "Yes, two beers this morning."))
    assert any("overlaps another fix" in d for d in n.dropped)
    assert any("no such line" in d for d in n.dropped)
    assert any("placeholders" in d for d in n.dropped)


def test_caption_fix_placeholders_ranges_and_sentence_ends():
    words = WORDS + mk(110.0, "Proof of employment within 30 days.") + mk(113.0, "Release, no contact with minors.")
    plan = base_plan()
    cap = hp.caption_model(plan, words, SPEAKERS)
    hp.caption_prompt("case file", cap["lines"], [])
    ids = {ln["text"]: ln["id"] for ln in cap["lines"]}
    l1, l2 = ids["Proof of employment within 30 days."], ids["Release, no contact with minors."]
    fixes = [{"line": ids["Yes, two beers this morning."], "text": "[inaudible]", "kind": "unintelligible", "why": ""},
             {"line": f"{l1}-{l2}", "text": "Proof of employment within 30 days of release. No contact with minors.",
              "kind": "misheard", "why": "word on the wrong side of the break"},
             {"line": ids["Did you drink before court today?"], "text": "Did you see [his name] today?",
              "kind": "misheard", "why": ""}]
    n = hp.Notes()
    got = {g[3]: g for g in hp.validate_caption_fixes(fixes, cap["lines"], plan, set(), n,
                                                      case_file="She did not see him that day.")}
    assert got[ids["Yes, two beers this morning."]][2] == "[inaudible]."          # still ends the sentence
    rng = got[f"{l1}-{l2}"]
    assert rng[0] < 110.0 < 113.0 < rng[1]                                      # covers both lines' words
    # a name placeholder is left out like a heard name (Nathan 2026-10-12 "Just leave it out"; backpack 2026-10-13)
    assert got[ids["Did you drink before court today?"]][2] == "Did you see today?"
    plan["caption_fixes"] = [g[:3] for g in got.values()]
    cap2 = hp.caption_model(plan, words, SPEAKERS)
    texts = [ln["text"] for ln in cap2["lines"]]
    assert "[inaudible]." in texts and "Proof of employment within 30 days of release." in texts
    far = [{"line": f"{l1}-{ids['Did you drink before court today?']}", "text": "x", "kind": "other", "why": ""}]
    assert hp.validate_caption_fixes(far, cap["lines"], plan, set(), hp.Notes()) == []   # not adjacent


def test_load_prep_reads_house_prep_format(tmp_path):
    import json
    house = tmp_path / "2025-01-02_abc_1_house"
    house.mkdir()
    prep = {"tool": "tools/house_prep.py", "ok": None, "case": "abc:1", "case_file": "x/CASE_FILE.md",
            "source": "work/abc.mp4", "offset": 0.0, "speakers_words": "x/speakers_words.json",
            "tiles": {"boyd": [1, 2, 3, 4], "defendant": [5, 6, 7, 8]}, "span": [10.0, 200.0],
            "fullcam": [[20.0, 25.0], [100.0, 130.0]], "boyd_off": [], "defendant_off": [[140.0, 150.0]],
            "plan_fields": {"case": "abc:1", "source": "work/abc.mp4", "offset": 0.0, "span": [10.0, 200.0],
                            "speakers_words": "x/speakers_words.json", "tiles": {"boyd": [1, 2, 3, 4],
                                                                                 "defendant": [5, 6, 7, 8]},
                            "boyd_off": [], "fullcam": [100.0, 130.0], "context_prompt": "Judge Boyd."}}
    (house / "PREP.json").write_text(json.dumps(prep), encoding="utf-8")
    p = hp.load_prep(house)
    assert p["fullcam"] == [100.0, 130.0] and p["fullcam_all"] == [[20.0, 25.0], [100.0, 130.0]]
    assert hp.case_date(p, house) == "JANUARY 2, 2025"
    prep["ok"] = False
    prep["refusal"] = "tiles: not a Zoom 2-up"
    (house / "PREP.json").write_text(json.dumps(prep), encoding="utf-8")
    with pytest.raises(SystemExit):
        hp.load_prep(house)


def test_second_full_camera_span_in_edit_blocks_and_brackets_skip_black_tile():
    plan = base_plan(fullcam=[100.0, 130.0], fullcam_all=[[20.0, 25.0], [100.0, 130.0]],
                     defendant_off=[[62.0, 70.0]])
    n = hp.Notes()
    hp.check_layout_breaks(plan, n)
    assert any("[20.0, 25.0]" in b for b in n.blockers)
    plan["overlays"] = [{"kind": "brackets", "at": 63.0, "dur": 3.0, "said_at": 63.0, "payload": ["defendant", "X"]}]
    hp.fix_brackets(plan, n)
    assert plan["overlays"] == []


def test_caption_fix_needs_evidence_never_a_guess():
    plan = base_plan()
    cap = hp.caption_model(plan, WORDS, SPEAKERS)
    hp.caption_prompt("case file", cap["lines"], [])
    lid = {ln["text"]: ln["id"] for ln in cap["lines"]}["Yes, two beers this morning."]
    guess = [{"line": lid, "text": "Yes, two shots of tequila.", "kind": "misheard", "why": "sounds like it"}]
    n = hp.Notes()
    assert hp.validate_caption_fixes(guess, cap["lines"], plan, set(), n, words=WORDS) == []
    assert any("guessed quote" in d for d in n.dropped)
    heard = [{"a": 62.5, "b": 65.0, "alt": "Yes, two shots this morning.", "alt_wide": "Yes, two shots this morning."}]
    fix = [{"line": lid, "text": "Yes, two shots this morning.", "kind": "misheard", "why": "medium.en"}]
    got = hp.validate_caption_fixes(fix, cap["lines"], plan, set(), hp.Notes(), spans=heard, words=WORDS)
    assert got and got[0][7].startswith("EAR-CHECK") and "shot" in got[0][7]
    in_file = hp.validate_caption_fixes(fix, cap["lines"], plan, set(), hp.Notes(), spans=heard, words=WORDS,
                                        case_file="He said he had two shots.")
    assert in_file and in_file[0][7] == ""                            # the case file backs it: no ear-check


def test_page_too_tall_is_split_per_reading():
    long_read = " ".join(["There's to be no contact with minors and no employment in a school."] * 3)
    words = WORDS + mk(110.0, long_read) + mk(125.0, long_read) + mk(140.0, long_read)
    plan = base_plan(pages=[{"on": 105.0, "off": 160.0, "title": "CONDITIONS",
                             "spans": [[110.0, 123.0], [125.0, 138.0], [140.0, 153.0]]}])
    n = hp.Notes()
    hp.fix_pages(plan, words, n)
    if hp.text_w("courbd", 38, "x") is None:
        pytest.skip("Courier Bold not installed")
    assert len(plan["pages"]) == 3 and all(len(p["spans"]) == 1 for p in plan["pages"])
    assert [p["on"] for p in plan["pages"]] == [110.0, 125.0, 140.0]
    assert any("split into one page per reading" in c for c in n.changes)
    short = base_plan(pages=[{"on": 95.0, "off": 110.0, "title": "X", "spans": [[100.0, 104.0]]}])
    n2 = hp.Notes()
    hp.fix_pages(short, WORDS, n2)
    assert short["pages"][0]["on"] == 99.0 and short["pages"][0]["off"] == 105.0 and not n2.blockers


def test_up_to_maximum_never_shown_flat():
    plan = base_plan()
    plan["intro"]["card"] = ["HE COULD FACE", "10 YEARS", "IN PRISON"]
    plan["intro"]["sources"][2] = {"fact": "up to ten years in prison", "a": 28.0, "b": 31.5}
    words = [dict(x) for x in WORDS if not 28.0 <= x["t"] < 32.0] + mk(28.0, "You face up to ten years in prison.")
    n = hp.Notes()
    hp.check_intro_sources(plan["intro"], words, plan, n)
    assert any("up to 10" in b for b in n.blockers)
    plan["intro"]["card"] = ["HE COULD FACE", "UP TO 10 YEARS", "IN PRISON"]
    n2 = hp.Notes()
    hp.check_intro_sources(plan["intro"], words, plan, n2)
    assert not any("up to 10" in b for b in n2.blockers)


def test_line_separators_never_reach_the_captions():
    """Seen on a real run: the brain wrote "But I am going to / recommend..." and "/ / And when you're..."."""
    words = WORDS + mk(110.0, "But I am going to.") + mk(111.6, "Recommend the life skills course.")
    plan = base_plan()
    cap = hp.caption_model(plan, words, SPEAKERS)
    hp.caption_prompt("case file", cap["lines"], [])
    ids = {ln["text"]: ln["id"] for ln in cap["lines"]}
    rng = f"{ids['But I am going to.']}-{ids['Recommend the life skills course.']}"
    fixes = [{"line": rng, "text": "But I am going to / recommend the life skills course. /.", "kind": "other", "why": ""}]
    got = hp.validate_caption_fixes(fixes, cap["lines"], plan, set(), hp.Notes(), words=words)
    assert got[0][2] == "But I am going to recommend the life skills course."


def test_name_suffix_after_a_masked_name_is_masked():
    plan = base_plan(names_masked={"Delgado": ""})
    words = WORDS + mk(175.0, "No contact with Marcus Delgado Jr. at all.")
    n = hp.Notes()
    hp.normalise_names(plan, words, n)
    assert plan["names_masked"].get("Jr") == ""


def test_run_checks_end_to_end_on_a_clean_plan():
    plan = base_plan(overlays=[{"kind": "tag", "at": None, "dur": 3.4, "payload": list(hp.BOYD_TAG)},
                               {"kind": "tag", "at": None, "dur": 3.0,
                                "payload": ["defendant", "The defendant", "charged with driving while intoxicated"]},
                               pop(102.5, said=101.0)],
                     react=[[62.5, 66.0, "his answer"]], defendant_leaves=None)
    n = hp.run_checks(plan, WORDS, set())
    assert n.blockers == [], n.blockers
    assert [o["kind"] for o in plan["overlays"]] == ["tag", "tag", "popup"]
    assert plan["overlays"][1]["payload"][2] == "CHARGED WITH DRIVING WHILE INTOXICATED"   # never truncated
    hp.finalize_sources(plan)
    assert plan["intro"]["sources"]["date"] == "stream date"
    assert not any(k.startswith("_") for k in plan["intro"])


# ------------------------------------------------------------------ review 2026-09-30

def test_a_written_plan_rechecks_with_its_dict_sources():
    """--check runs the checks on a plan as written (intro.sources is the spec's {fact: "a-b"}): it used to crash."""
    plan = base_plan(react=[[62.5, 66.0, "his answer"]])
    n = hp.run_checks(plan, WORDS, set())
    hp.finalize_sources(plan)
    assert isinstance(plan["intro"]["sources"], dict)
    again = copy.deepcopy(plan)
    n2 = hp.run_checks(again, WORDS, set())
    assert n2.blockers == n.blockers == []
    assert [s["fact"] for s in again["intro"]["sources"]] == [s[0] for s in again["intro"]["_source_check"]]
    assert "date" not in [s["fact"] for s in again["intro"]["sources"]]      # "stream date" is not a window


def test_card_must_be_three_lines():
    plan = base_plan()
    plan["intro"]["card"] = ["UP TO 10 YEARS", "IN PRISON"]
    assert any("three lines" in b for b in hp.run_checks(plan, WORDS, set()).blockers)
    assert hp.intro_card(plan["intro"]) is None


def test_popup_definition_numbers_must_be_said_and_new_words_are_flagged():
    plan = base_plan(overlays=[{"kind": "popup", "at": 102.5, "dur": 4.0, "said_at": 101.0,
                                "payload": ["IGNITION INTERLOCK", "A device checked every 30 days", "stops the car"]}])
    n = hp.Notes()
    hp.check_overlay_facts(plan, WORDS, n)
    assert plan["overlays"] == [] and any("[\'30\']" in d for d in n.dropped)
    plan = base_plan(overlays=[pop(102.5, said=101.0)])
    n = hp.Notes()
    hp.check_overlay_facts(plan, WORDS, n)
    assert len(plan["overlays"]) == 1 and any(w.startswith("REVIEW-REQUIRED: popup 'IGNITION INTERLOCK'")
                                              for w in n.warnings)


def test_a_number_in_the_tag_line_must_be_said():
    plan = base_plan(overlays=[{"kind": "tag", "at": None, "dur": 3.0,
                                "payload": ["defendant", "THE DEFENDANT", "4TH DWI OFFENSE"]}])
    n = hp.Notes()
    hp.check_overlay_facts(plan, WORDS, n)
    assert any("number 4" in b for b in n.blockers)


def test_speaker_labels_that_stop_before_the_edit_ends_are_flagged():
    plan = base_plan(speakers_words_range=[20.0, 120.0])                # edit 15-180: 60 s past the labels
    n = hp.Notes()
    hp.check_speaker_coverage(plan, n)
    assert any("REVIEW-REQUIRED" in w and "120.0-180.0" in w for w in n.warnings)
    n2 = hp.Notes()
    hp.check_speaker_coverage(base_plan(speakers_words_range=[14.0, 178.0]), n2)
    assert n2.warnings == []


def test_two_shot_over_a_black_defendant_tile_is_blocked():
    plan = base_plan(two_shots=[[60.0, 70.0, "x"]], defendant_off=[[65.0, 66.0]])
    n = hp.Notes()
    hp.check_layout_breaks(plan, n)
    assert any("two_shot" in b and "black" in b for b in n.blockers)


def test_the_video_never_opens_mid_slide():
    plan = base_plan(cold_open=[150.0, 154.0], two_shots=[[150.1, 156.0, "hook"], [40.0, 50.0, "other"]])
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    assert plan["two_shots"][0][0] == 149.4 and plan["two_shots"][1][0] == 40.0 and n.changes


def test_paper_title_never_claims_an_official_record():
    it = good_intro()
    it["paper_title"] = "COURT TRANSCRIPT"
    n = hp.Notes()
    hp.check_intro_layout(it, n)
    assert any("official court record" in b for b in n.blockers)
    it["paper_title"] = "FROM THE HEARING"
    n2 = hp.Notes()
    hp.check_intro_layout(it, n2)
    assert not any("official" in b for b in n2.blockers)


def test_a_verified_name_needs_its_record():
    it = good_intro()
    it.update(name="JOHN EXAMPLE", name_verified=True)
    n = hp.Notes()
    hp.check_intro_name(it, n)
    assert any("name_record" in b for b in n.blockers)
    it["name_record"] = {"name": "John Example", "source": "Bexar County records search, cause 2023CR0000"}
    n2 = hp.Notes()
    hp.check_intro_name(it, n2)
    assert n2.blockers == []


def test_boyd_shots_are_kept_inside_the_edit():
    plan = base_plan(boyd_shots=[[5.0, 30.0, "lawyer off camera"], [185.0, 190.0, "gone"]])
    hp.fix_ranges(plan, hp.Notes())
    assert plan["boyd_shots"] == [[15.0, 30.0, "lawyer off camera"]]


def test_caption_mirror_widens_cut_edges_like_the_renderer():
    """With trim_edge_db the mirror uses tools/house_trim.py exactly as the renderer does (body times match)."""
    plan = base_plan(trim_edge_db=-50.0)
    hop = 0.02
    db = np.full(int((plan["span"][1] - plan["span"][0]) / hop), -120.0)
    db[int((31.2 - 10.0) / hop):int((31.6 - 10.0) / hop)] = -30         # speech after "prison." the words missed
    plain = hp.caption_model(base_plan(), WORDS, SPEAKERS)
    quiet = hp.caption_model(plan, WORDS, SPEAKERS, db=np.full_like(db, -120.0))
    assert quiet["segs"] == plain["segs"] and quiet["dur"] == plain["dur"]      # nothing loud: the old cut exactly
    wide = hp.caption_model(plan, WORDS, SPEAKERS, db=db)
    assert wide["dur"] > plain["dur"]
    import house_trim
    segs = house_trim.widen(house_trim.segments(wide["words"], 15.0, 180.0), db, 10.0, -50.0)
    assert wide["segs"] == segs


def test_cuts_leave_a_stretch_and_its_captions_out():
    """A plan "cut" drops the words that start inside it and no kept segment overlaps it; no cuts, nothing changes."""
    plain = hp.caption_model(base_plan(), WORDS, SPEAKERS)
    cut = hp.caption_model(base_plan(cuts=[[99.5, 111.0, "the same conditions read again"]]), WORDS, SPEAKERS)
    assert not any(99.5 <= x["t"] < 111.0 for ln in cut["lines"] for x in ln["words"])
    assert any(100.0 <= ln["a"] < 111.0 for ln in plain["lines"])
    assert all(b <= 99.5 or a >= 111.0 for a, b in cut["segs"])
    assert cut["dur"] < plain["dur"]
    assert hp.caption_model(base_plan(cuts=[]), WORDS, SPEAKERS)["segs"] == plain["segs"]


def test_a_cold_open_without_a_two_shot_gets_one():
    plan = base_plan(cold_open=[150.0, 154.0], two_shots=[], react=[])
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    assert [r[:2] for r in plan["two_shots"]] == [[149.4, 154.4]]


def test_a_react_around_the_cold_open_gives_way_to_both_faces():
    """h0UH9b8ymco:11381 (2026-10-01): the hook sat inside a react hold on him, the guard skipped it, and the
    renderer would have opened on his face alone. The react keeps its parts on either side."""
    plan = base_plan(cold_open=[150.0, 154.0], two_shots=[], react=[[140.0, 165.0, "hold"], [152.0, 153.5, "tiny"]])
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    assert [r[:2] for r in plan["two_shots"]] == [[149.4, 154.4]]
    assert [r[:2] for r in plan["react"]] == [[140.0, 149.4], [154.4, 165.0]]
    assert all(r[2] == "hold" for r in plan["react"])


@pytest.mark.parametrize("shot_default,want_at", [("both", 152.5), ("speaker", 154.9)])
def test_bracket_timing_respects_current_two_shot_and_explicit_legacy_mode(shot_default, want_at):
    """The current two-shot keeps the word timing; an explicitly selected legacy speaker shot may slide."""
    br = {"kind": "brackets", "at": 152.5, "dur": 2.5, "said_at": 152.5, "payload": ["defendant", "DIRTY"]}
    plan = base_plan(cold_open=[150.0, 154.0], react=[[145.0, 165.0, "hold"]], overlays=[br], shot_default=shot_default)
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    hp.fix_brackets(plan, n)
    assert plan["overlays"] and plan["overlays"][0]["at"] == want_at and not n.dropped
    covers = any(r[0] <= want_at - 0.3 and want_at + 2.8 <= r[1] for r in plan["react"])
    assert covers is (shot_default == "speaker")


@pytest.mark.parametrize("shot_default", ["both", "speaker"])
def test_two_shot_keeps_brackets_and_legacy_mode_refuses_an_excessive_slide(shot_default):
    br = {"kind": "brackets", "at": 150.0, "dur": 2.0, "said_at": 150.0, "payload": ["defendant", "X"]}
    plan = base_plan(cold_open=[148.0, 156.0], react=[[140.0, 170.0, "hold"]], overlays=[br], shot_default=shot_default)
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    hp.fix_brackets(plan, n)
    if shot_default == "both":
        assert plan["overlays"] == [br] and br["at"] == 150.0 and not n.dropped
    else:
        assert not plan["overlays"] and any("two-shot" in d for d in n.dropped)


# Nathan 2026-10-01: "in the beggening where it boxes their face and says 'the defendant' on the side you should
# always put their name and age"
def _w(text):
    return [{"t": float(i), "e": i + 0.5, "w": tok} for i, tok in enumerate(text.split())]


def test_the_name_and_age_are_read_from_the_record_call():
    w = _w("Court is calling 2021 CR 3272, State of Texas versus Josue Ramirez. Okay, and are you Josue Torres "
           "Ramirez? Yes, Your Honor. All right, how old are you? Twenty-one years old.")
    names, age = hp.heard_defendant(w)
    assert names[0] == "Josue Torres Ramirez" and "Josue Ramirez" in names and age == 21


def test_find_defendant_takes_the_record_spelling_or_says_why_not(monkeypatch):
    from boydclips import records
    calls = []

    def confirm(heard, day, age, **_kw):   # records.confirm_defendant takes hearing_text= since 64a60de
        calls.append((heard, str(day), age))
        return {"name": "Josue Torres Ramirez", "age": 20, "source": "jail"} if heard == "Josue Torres Ramirez" else None

    monkeypatch.setattr(records, "confirm_defendant", confirm)
    w = _w("are you Josue Torres Ramirez? Yes. how old are you? 20 years old")
    rec, why = hp.find_defendant(w, "AUGUST 14, 2023")
    assert rec["name"] == "Josue Torres Ramirez" and rec["age"] == 20 and not why
    assert calls[0] == ("Josue Torres Ramirez", "2023-08-14", 20)
    monkeypatch.setattr(records, "confirm_defendant", lambda *a, **_kw: None)
    rec, why = hp.find_defendant(w, "AUGUST 14, 2023")
    assert rec is None and "no single jail record" in why


def test_a_tag_without_the_name_or_age_is_flagged():
    it = good_intro()
    it.update(name="", name_verified=False, name_lookup="records lookup failed (CaptchaWall)")
    n = hp.Notes()
    hp.check_intro_name(it, n)
    assert any("THE DEFENDANT" in w and "CaptchaWall" in w for w in n.warnings)
    it.update(name="JOHN EXAMPLE", name_verified=True, name_record={"name": "John Example", "source": "jail"}, age=None)
    n2 = hp.Notes()
    hp.check_intro_name(it, n2)
    assert any("no age" in w for w in n2.warnings) and not n2.blockers


def test_confirm_defendant_needs_one_person_with_that_age_and_keeps_the_dob_private(monkeypatch):
    from datetime import date
    from boydclips import records
    hits = [{"defendantName": "RAMIREZ, JOSUE TORRES", "defendantDOB": "2002-12-30T00:00:00-06:00", "defendantSONum": "1"},
            {"defendantName": "RAMIREZ, JOSUE", "defendantDOB": "1980-11-17T00:00:00-06:00", "defendantSONum": "2"}]
    monkeypatch.setattr(records, "jail_search", lambda q, size=25, offset=0: {"total": 2, "hits": hits})
    rec = records.confirm_defendant("Josue Torres Ramirez", date(2023, 8, 14), 20)
    assert rec["name"] == "Josue Torres Ramirez" and rec["age"] == 20 and "2002" not in str(rec)
    assert records.confirm_defendant("Josue Torres Ramirez", date(2023, 8, 14), 35) is None   # wrong age
    assert records.confirm_defendant("Josue Ramirez", date(2023, 8, 14), None) is None        # two people


def test_a_first_and_middle_name_alone_never_picks_a_person(monkeypatch):
    """8BpyYIAS6b8:2532: the call read "Jacob Christian delion"; "Jacob Christian", 28, matched VERNAL, CHRISTIAN
    JACOB - another man. The surname must be heard (one caption letter off is fine: "Delon" for DELEON)."""
    from datetime import date
    from boydclips import records
    hits = [{"defendantName": "VERNAL, CHRISTIAN JACOB", "defendantDOB": "1996-01-02T00:00:00-06:00", "defendantSONum": "1"},
            {"defendantName": "DELEON, JACOB CHRISTIAN", "defendantDOB": "1996-03-04T00:00:00-06:00", "defendantSONum": "2"}]
    monkeypatch.setattr(records, "jail_search", lambda q, size=25, offset=0: {"total": 2, "hits": hits})
    assert records.confirm_defendant("Jacob Christian", date(2024, 7, 9), 28) is None
    rec = records.confirm_defendant("Jacob Delon", date(2024, 7, 9), 28)
    assert rec and rec["name"] == "Jacob Christian Deleon" and rec["age"] == 28


def test_a_one_year_gap_between_the_record_and_the_court_is_the_same_person(monkeypatch):
    """DELEON, JACOB CHRISTIAN was 27 on the stream date and said "28" in court; two years off is someone else."""
    from datetime import date
    from boydclips import records
    hits = [{"defendantName": "DELEON, JACOB CHRISTIAN", "defendantDOB": "1996-07-20T00:00:00-06:00", "defendantSONum": "2"}]
    monkeypatch.setattr(records, "jail_search", lambda q, size=25, offset=0: {"total": 1, "hits": hits})
    rec = records.confirm_defendant("Jacob Christian Delon", date(2024, 7, 9), 28)
    assert rec["age"] == 28 and "said 28 in court" in rec["source"]
    assert records.confirm_defendant("Jacob Christian Delon", date(2024, 7, 9), 30) is None


def test_a_report_page_around_the_cold_open_gives_way_to_both_faces():
    """8BpyYIAS6b8:2532 (2026-10-01): the cocaine hook was read while the RESTITUTION CLAIMS page was up, and the
    renderer shows a page over a two-shot - the video opened on the page with Boyd small."""
    page = {"on": 140.0, "off": 168.0, "spans": [[140.0, 144.0], [146.0, 148.0], [151.0, 153.0], [158.0, 160.0],
                                                  [163.0, 166.0]], "title": "RESTITUTION CLAIMS", "subtitle": "As read by the Court"}
    plan = base_plan(cold_open=[150.0, 154.0], two_shots=[[149.4, 154.4, "hook"]], react=[], pages=[page])
    n = hp.Notes()
    hp.check_cold_open_slide(plan, n)
    assert [(p["on"], p["off"]) for p in plan["pages"]] == [(140.0, 148.2), (155.6, 168.0)]
    assert plan["pages"][0]["spans"] == [[140.0, 144.0], [146.0, 148.0]]
    assert plan["pages"][1]["spans"] == [[158.0, 160.0], [163.0, 166.0]] and "continued" in plan["pages"][1]["subtitle"]


def test_a_dialogue_opening_is_never_silent():
    """mother render 1 (2026-10-08) lost its narrated intro to opening.mode 'dialogue' with nothing saying so."""
    n = hp.Notes()
    hp.check_opening_mode({"opening": {"mode": "dialogue", "reason": ""}}, n)
    assert n.blockers and "NO narrated case-file intro" in n.blockers[0]
    n = hp.Notes()
    hp.check_opening_mode({"opening": {"mode": "dialogue",
                                       "reason": "the cold open already states the charge and the plea"}}, n)
    assert not n.blockers and n.warnings[0].startswith("NO NARRATED INTRO")
    n = hp.Notes()
    hp.check_opening_mode({"opening": {"mode": "narrated", "reason": ""}}, n)   # control: narrated is untouched
    assert not n.blockers and not n.warnings


# ------------------------------------------------------------------ the stranger test on the cold open (2026-10-10)

LINE = "This is why you're going in custody. You are extremely high today."


def _gate(call, plan=None, n=None, b_cur=None):
    return hp.stranger_gate(call, {}, "2025-06-03", WORDS, set(), "SYS", "USER", plan or base_plan(), n or hp.Notes(),
                            b_cur or {"x": 1})


def _verdict(ok, missing="", reason=""):
    return {"pass": ok, "missing": missing, "reason": reason}


def test_failing_opening_blocks_after_one_replan_attempt():
    labels = []

    def call(label, sys_, user_, schema, cache):
        labels.append(label)
        if label == "house_cold_check":
            assert user_.startswith("OPENING LINE: ") and "SYS" not in user_ and "USER" not in user_
            return _verdict(False, "who is going in custody", "no subject")
        return None                                         # the re-plan call returns nothing
    plan, n, _ = _gate(call)
    assert labels == ["house_cold_check", "house_cold_replan"]
    assert any(b.startswith("opening failed the stranger test: who is going in custody") for b in n.blockers)
    oc = plan["opening_check"]
    assert oc["pass"] is False and oc["line"] == LINE and len(oc["tries"]) == 1


def test_failing_opening_is_replanned_once_and_the_new_one_can_pass(monkeypatch):
    seen = []

    def call(label, sys_, user_, schema, cache):
        seen.append(label)
        if label == "house_cold_check":
            return _verdict(len([s for s in seen if s == "house_cold_check"]) == 2)
        assert "STRANGER TEST FAILED" in user_ and "who is involved" in user_
        return {"new": 1}
    monkeypatch.setattr(hp, "assemble", lambda prep, b, date: base_plan(cold_open=[60.0, 63.0]))
    monkeypatch.setattr(hp, "run_checks", lambda plan, words, extra: hp.Notes())
    plan, n, b = _gate(call)
    assert seen == ["house_cold_check", "house_cold_replan", "house_cold_check"]
    assert n.blockers == [] and plan["opening_check"]["pass"] is True and len(plan["opening_check"]["tries"]) == 2
    assert plan["opening_check"]["line"] == "Did you drink before court today?" and b == {"new": 1}


def test_passing_opening_passes_with_one_call_and_is_recorded():
    calls = []

    def call(label, *a):
        calls.append(label)
        return _verdict(True)
    plan, n, _ = _gate(call)
    assert calls == ["house_cold_check"] and n.blockers == []
    assert plan["opening_check"]["pass"] is True and plan["opening_check"]["version"]


def test_a_check_that_cannot_run_blocks_and_never_replans():
    for broken in (lambda *a: (_ for _ in ()).throw(RuntimeError("down")), lambda *a: None):
        calls = []

        def call(label, *a, _b=broken):
            calls.append(label)
            return _b()
        plan, n, _ = _gate(call)
        assert calls == ["house_cold_check"]
        assert any("failed the stranger test" in b and "could not run" in b for b in n.blockers)


def test_a_recorded_test_for_another_line_or_no_record_blocks():
    n = hp.Notes()
    hp.check_cold_record(base_plan(), WORDS, n)
    assert any("no stranger-test record" in b for b in n.blockers)
    n = hp.Notes()
    hp.check_cold_record(base_plan(opening_check={"line": "something else", "pass": True}), WORDS, n)
    assert any("changed after its stranger test" in b for b in n.blockers)
    n = hp.Notes()
    hp.check_cold_record(base_plan(opening_check={"line": LINE, "pass": True}), WORDS, n)
    assert n.blockers == []


def test_cold_open_played_again_in_the_body_is_flagged_unless_cut():
    n = hp.Notes()
    hp.check_cold_open_replay(base_plan(), n)
    assert any("COLD OPEN REPLAYED" in w for w in n.warnings)
    n = hp.Notes()
    hp.check_cold_open_replay(base_plan(cuts=[[149.0, 155.0, "the hook plays once, up front"]]), n)
    assert n.warnings == []
    n = hp.Notes()                                           # a cold open outside the edit cannot replay
    hp.check_cold_open_replay(base_plan(edit=[15.0, 100.0]), n)
    assert n.warnings == []


def _noreplay(**kw):
    return base_plan(cold_open_rule=hp.COLD_OPEN_RULE, **kw)


def test_new_plan_omits_the_cold_open_span_and_passes():
    plan = _noreplay(cold_open=[150.0, 152.4])
    n = hp.Notes()
    hp.cut_cold_open_from_body(plan, WORDS, n)
    cut = [c for c in plan["cuts"] if c[2].endswith(hp.COLD_OPEN_CUT_WHY)]
    assert len(cut) == 1 and cut[0][0] <= 150.0 and cut[0][1] >= 152.4
    assert plan["cold_open_omit"] == [cut[0][0], cut[0][1]]     # the renderer takes the cold open, then cuts this
    assert any("omitted from the body" in c for c in n.changes)
    n2 = hp.Notes()
    hp.check_cold_open_replay(plan, n2)
    assert n2.blockers == [] and n2.warnings == []
    before = [list(c) for c in plan["cuts"]]
    hp.cut_cold_open_from_body(plan, WORDS, hp.Notes())      # idempotent (run_checks runs more than once)
    assert plan["cuts"] == before


def test_new_plan_that_replays_the_cold_open_is_blocked():
    n = hp.Notes()
    hp.check_cold_open_replay(_noreplay(), n)
    assert any("COLD OPEN REPLAYED" in b for b in n.blockers) and n.warnings == []


def test_old_reviewed_plan_only_warns_and_is_not_cut():
    plan = base_plan(reviewed=True)
    n = hp.Notes()
    hp.cut_cold_open_from_body(plan, WORDS, n)
    assert "cuts" not in plan and n.changes == []
    hp.check_cold_open_replay(plan, n)
    assert n.blockers == [] and any("COLD OPEN REPLAYED" in w for w in n.warnings)


def test_cold_open_cut_grows_to_sentence_boundaries_and_keeps_neighbours():
    plan = _noreplay(cold_open=[150.8, 151.6])               # mid-sentence inside "This is why you're going in custody."
    hp.cut_cold_open_from_body(plan, WORDS, hp.Notes())
    a, b, why = plan["cuts"][0]
    sent = [x for x in WORDS if 150.0 <= x["t"] < 152.5]
    assert a <= sent[0]["t"] and a > WORDS[WORDS.index(sent[0]) - 1]["e"] - 1e-6   # starts at the sentence start
    assert b >= sent[-1]["e"] and b <= 152.5 + 1e-6                               # ends before the next sentence
    assert why == hp.COLD_OPEN_CUT_WHY


def test_cold_open_cut_merges_with_an_overlapping_cut():
    plan = _noreplay(cold_open=[150.0, 152.4], cuts=[[151.0, 160.0, "paperwork"]])
    hp.cut_cold_open_from_body(plan, WORDS, hp.Notes())
    assert len(plan["cuts"]) == 1 and plan["cuts"][0][1] == 160.0 and "paperwork" in plan["cuts"][0][2]


def test_assemble_stamps_the_rule():
    assert hp.assemble.__code__.co_consts and "cold_open_rule" in hp.assemble.__code__.co_names + hp.assemble.__code__.co_consts


def test_audience_evidence_reaches_the_planner_message(monkeypatch):
    import boydclips.audience as aud
    monkeypatch.setattr(aud, "editor_brief", lambda path=None: "LONG-FORM: viewers left at the dead air")
    out = hp.audience_user("CASE X")
    assert out.startswith("CASE X") and "AUDIENCE EVIDENCE" in out and "viewers left at the dead air" in out
    monkeypatch.setattr(aud, "editor_brief", lambda path=None: "")
    assert hp.audience_user("CASE X") == "CASE X"
