"""Code that enforced a dead rule, found by the 2026-10-04 rules audit (docs/RULES-AUDIT-2026-10-04.md).

1. locked_packaging's no-brain fallback titles still opened with "Judge Boyd + verb", the formula the brain prompt
   forbids and the 2026-10-01 title rule replaced (lead with the person and what happened; never open with the judge).
2. The house long-form route had no length check: SPEC section 4 says 8-20 minutes and the 2026-10-04 pizza sequel
   rendered 5:24 with nothing said.
"""
from boydclips import house
from boydclips import locked_packaging as locked

TEXT = "Why did you never report? I revoke your probation. I sentence you to eight months in state jail."
FIELDS = {"violation": "never reporting", "outcome": "eight months", "hook_line": "Why did you never report?"}


def _titles(pkg):
    return [p["title"] for p in pkg["packaging_pairs"]]


def test_fallback_titles_never_open_with_the_judge():
    for fields, text in ((FIELDS, TEXT),
                         ({**FIELDS, "hook_line": "You never reported."}, "You never reported. " + TEXT)):
        titles = _titles(locked.build(fields, text))
        assert len(titles) == 3
        for title in titles:
            assert not locked.title_opens_with_judge(title), title
            assert "Judge Boyd Confronts" not in title and "Judge Boyd Wants Answers" not in title, title
            assert len(title) <= 70, title


def test_fallback_titles_keep_the_case_facts():
    a, b, c = _titles(locked.build(FIELDS, TEXT))
    assert "failure to report" in a
    assert "Orders Jail Time After a failure to report" in b
    assert "Why did you never report?" in c and "Eight Months" in c


def test_house_length_note_flags_outside_8_to_20_minutes():
    # 2026-10-14 SPEC "story decides length": no default floor; a configured floor still flags
    assert house.length_note(324.0) is None
    assert "under" in (house.length_note(324.0, min_s=480.0) or "")   # the pizza sequel, 5:24
    assert house.length_note(610.0) is None                                                # jumpsuit, 10:10
    assert "over" in house.length_note(1500.0)
    assert house.length_note(None) is None
    assert house.length_note(500.0, min_s=540.0) is not None                               # reads the config floor
