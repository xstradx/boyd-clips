import pytest

from boydclips import cover_gen, locked_packaging as lp

SRC = "You broke into a church. No, you used a crowbar. Do you understand? Why are you not reporting? Not when it's closed."
BASE = {"A": "Judge Boyd Calls Out Man Who Broke Into a Church", "B": "Judge Boyd Gives Church Break-In Man 90 Days",
        "C": "Judge Boyd Hears Why He Needed a Crowbar at Church", "B_thumb": "90 DAYS IN CUSTODY",
        "C_banner": "BROKE INTO CHURCH", "cover_text": "NOT WHEN IT'S CLOSED", "defendant_look": "nervous"}


def test_a_thumb_must_be_boyds_exact_statement():
    ok = lp.check_titles({**BASE, "A_thumb": "You used a crowbar"}, ["90 days"], (), SRC)
    assert ok["A_thumb"] == "YOU USED A CROWBAR"
    with pytest.raises(ValueError, match="question"):
        lp.check_titles({**BASE, "A_thumb": "Why are you not reporting?"}, ["90 days"], (), SRC)
    with pytest.raises(ValueError, match="exact words"):
        lp.check_titles({**BASE, "A_thumb": "You broke into God's house"}, ["90 days"], (), SRC)


def test_weak_copy_steps_are_blocked_not_generated(tmp_path):
    plan = [{"step": k} for k in ("A_base", "B", "C", "A", "cover")]
    plan[2]["blocked"] = "click check 4: quirky label"
    record = {"plan": plan}
    assert cover_gen._plan_order(record, None, tmp_path) == ["A_base", "B", "A", "cover"]
    with pytest.raises(cover_gen.CoverGenError, match="blocked"):
        cover_gen._plan_order(record, ["C"], tmp_path)
