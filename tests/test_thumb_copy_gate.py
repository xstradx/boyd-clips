import pytest

from boydclips import cover_gen, locked_packaging as lp

SRC = "You broke into a church. No, you used a crowbar. Do you understand? Why are you not reporting? Not when it's closed."
BASE = {"A": "Man Who Broke Into a Church Gets Called Out in Court", "B": "Church Break-In Man Gets 90 Days From Judge Boyd",
        "C": "He Says He Needed a Crowbar at Church", "B_thumb": "90 DAYS IN CUSTODY",
        "C_banner": "BROKE INTO CHURCH", "cover_text": "NOT WHEN IT'S CLOSED", "defendant_look": "nervous"}


def test_a_thumb_must_be_boyds_exact_words_and_may_be_a_question():
    ok = lp.check_titles({**BASE, "A_thumb": "You used a crowbar"}, ["90 days"], (), SRC)
    assert ok["A_thumb"] == "YOU USED A CROWBAR"
    # 2026-10-12: a question is allowed (it was refused as "use Boyd's blunt statement"); the words must still be hers
    asked = lp.check_titles({**BASE, "A_thumb": "Why are you not reporting?"}, ["90 days"], (), SRC)
    assert asked["A_thumb"] == "WHY ARE YOU NOT REPORTING?"
    with pytest.raises(ValueError, match="exact words"):
        lp.check_titles({**BASE, "A_thumb": "You broke into God's house"}, ["90 days"], (), SRC)
    with pytest.raises(ValueError, match="exact words"):
        lp.check_titles({**BASE, "A_thumb": "Why did you not report?"}, ["90 days"], (), SRC)


def test_a_cover_may_be_a_question_but_must_use_words_from_the_hearing():
    ok = lp.check_titles({**BASE, "cover_text": "Why are you not reporting?"}, ["90 days"], (), SRC)
    assert ok["cover_text"] == "WHY ARE YOU NOT REPORTING?"
    with pytest.raises(ValueError, match="no word from the hearing"):
        lp.check_titles({**BASE, "cover_text": "GOLDFISH PARADE BANANAS?"}, ["90 days"], (), SRC)


def test_a_weak_cover_is_advice_not_a_hold():
    """Was test_a_weak_cover_is_blocked_not_generated. spec/SPEC.md section 5: an AI score advises.
    A PENDING.json written before 2026-10-05 still carries a "blocked" flag; it no longer holds."""
    record = {"plan": [{"step": "cover", "blocked": "click check 4: quirky label"}]}
    assert cover_gen._plan_order(record, None) == ["cover"]
    assert cover_gen._plan_order(record, ["cover"]) == ["cover"]
    assert cover_gen._plan_order({"plan": [{"step": "cover", "advisory": "click check 4: x"}]}, None) == ["cover"]
    with pytest.raises(cover_gen.CoverGenError, match="not in this package's plan"):    # a wrong step is still refused
        cover_gen._plan_order(record, ["A"])


def test_title_may_state_a_spoken_time_but_not_as_the_sentence():
    """WQMMqJp9s0g:4321: "five years ago" was her last job, said in court;
    the title stating it was refused as an unordered sentence. A time
    offered only as a choice still may not be titled as what he got."""
    # unpunctuated, as the word stream is: one "sentence", so only the
    # durations list counts as ordered
    src = (SRC.replace(".", "").replace("?", "") + " when's the last time you had employment five years ago"
           " I'm sorry five years ago I will sentence him to three years in prison or I'll continue him")
    base = {**BASE, "B_thumb": "90 DAYS", "cover_text": "90 DAYS"}
    ok = lp.check_titles({**base, "C": "Mom Admits She Hasn't Worked in 5 Years"}, ["90 days"], (), src)
    assert ok["titles"][2] == "Mom Admits She Hasn't Worked in 5 Years"
    with pytest.raises(ValueError, match="did not order"):
        lp.check_titles({**base, "C": "Church Break-In Man Gets 3 Years in Prison"}, ["90 days"], (), src)
    with pytest.raises(ValueError, match="nobody said"):
        lp.check_titles({**base, "C": "Mom Admits She Hasn't Worked in 8 Years"}, ["90 days"], (), src)
    # the thumbnail keeps the ordered-only rule: a spoken, unordered time fails
    with pytest.raises(ValueError, match="did not order"):
        lp.check_titles({**base, "B_thumb": "90 DAYS 5 YEARS"}, ["90 days"], (), src)


def test_cover_angle_accepts_a_close_word_form_not_an_invented_one():
    shown = "you know you are not supposed to drink alcohol i had a beer i am going to extend you"
    assert lp.angle_miss("DRANK A BEER, GOT EXTENDED", shown) == ""        # bHAuH5U4NYI:8338
    assert "robbed" in lp.angle_miss("ROBBED A BANK, GOT EXTENDED", shown)


def test_comma_joined_headlines_are_refused():
    """Nathan 2026-09-29 on 'BROKE INTO CHURCH, JAILED': 'those thumbnails ... are slop'."""
    src = "You broke into a church. No, you used a crowbar. Why are you not reporting? Not when it's closed."
    ok = lp.check_titles({**BASE, "C_banner": "BROKE INTO CHURCH"}, ["90 days"], (), src)
    assert ok["C_banner"] == "BROKE INTO CHURCH"
    with pytest.raises(ValueError, match="comma-joined"):
        lp.check_titles({**BASE, "C_banner": "BROKE INTO CHURCH, JAILED"}, ["90 days"], (), src)
    with pytest.raises(ValueError, match="comma-joined"):
        lp.check_titles({**BASE, "cover_text": "CROWBAR CHURCH, LOCKED UP"}, ["90 days"], (), src)
