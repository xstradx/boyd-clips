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


def test_weak_copy_is_never_queued_for_image_credits(tmp_path):
    pkg = {"click_check": {"weak": ["C"], "scores": {"C": {"score": 4, "reason": "quirky label"}}},
           "short_cover_text": "90 DAYS"}
    with pytest.raises(cover_gen.CoverGenError, match="click check"):
        cover_gen.prepare(tmp_path / "x.mp4", 0.0, {}, pkg, tmp_path, {}, landscape=False)
    assert not (tmp_path / "thumbs" / "PENDING.json").exists()
