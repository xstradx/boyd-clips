"""A quote on a thumbnail or title must be in the hearing word for word (2026-10-04, poll-worker set)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import package_case as pc  # noqa: E402

SAID = pc._norm_words("Now if you're saying he punched you first then you want to say it's self-defense. "
                      "All this is is my self-defense because nobody wants the harassment")


def concepts(a_words="PUNCHED A POLL WORKER", c_title="He Punched a Poll Worker Over a Campaign Hat"):
    return {"A": {"title": "64-Year-Old Punched a Poll Worker", "words": a_words},
            "B": {"title": "Man Walks Out Smiling", "left_label": "HIT A POLL WORKER", "right_label": "WHY IS HE SMILING?"},
            "C": {"title": c_title, "words": "OVER A CAMPAIGN HAT?"}}


def test_an_invented_quote_is_caught():
    bad = pc.unsaid_quotes(concepts(a_words="“SHE SWUNG FIRST!”"), SAID)
    assert bad == {"A": ["SHE SWUNG FIRST!"]}


def test_a_real_quote_passes_in_curly_or_straight_quotes():
    assert pc.unsaid_quotes(concepts(a_words="“ALL THIS IS IS MY SELF-DEFENSE”"), SAID) == {}
    assert pc.unsaid_quotes(concepts(c_title='He Said "My Self-Defense"'), SAID) == {}


def test_words_without_quotes_are_not_quote_checked():
    assert pc.unsaid_quotes(concepts(), SAID) == {}
