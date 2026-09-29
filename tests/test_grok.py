"""Grok second critic: merged scores, opt-in only, Claude alone when Grok is down."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

from boydclips import grok, locked_packaging

CLAUDE = {"A": {"score": 8, "reason": "c-A"}, "B": {"score": 7, "reason": "c-B"},
          "C": {"score": 5, "reason": "c-C"}, "cover": {"score": 9, "reason": "c-cover"}}
GROK = {"A": {"score": 4, "reason": "g-A"}, "B": {"score": 9, "reason": "g-B"},
        "C": {"score": 5, "reason": "g-C"}, "cover": {"score": 8, "reason": "g-cover"}}


def _analyzer(flag):
    return SimpleNamespace(cfg=SimpleNamespace(get=lambda k, d=None: flag if k == "analysis.grok_critic" else d),
                           log=Mock())


def test_lower_score_wins_and_both_are_recorded():
    with patch.object(grok, "click_check", return_value=GROK):
        out = locked_packaging._with_grok(_analyzer(True), {}, CLAUDE)
    assert out["A"] == {"score": 4, "reason": "[grok] g-A", "claude": 8, "grok": 4}
    assert out["B"] == {"score": 7, "reason": "c-B", "claude": 7, "grok": 9}
    assert out["C"]["score"] == 5 and out["C"]["reason"] == "c-C"      # tie keeps Claude's reason


def test_off_unless_config_is_literally_true():
    # Mock analyzers in the older tests answer every cfg.get with a Mock (truthy)
    for analyzer in (_analyzer(False), _analyzer(None), Mock(), SimpleNamespace()):
        with patch.object(grok, "click_check") as called:
            assert locked_packaging._with_grok(analyzer, {}, CLAUDE) is CLAUDE
        called.assert_not_called()


def test_grok_down_keeps_claude_scores():
    analyzer = _analyzer(True)
    with patch.object(grok, "click_check", side_effect=grok.GrokError("login expired")):
        out = locked_packaging._with_grok(analyzer, {}, CLAUDE)
    assert {k: v["score"] for k, v in out.items()} == {k: v["score"] for k, v in CLAUDE.items()}
    assert all(v["grok"] is None for v in out.values())
    analyzer.log.warning.assert_called_once()


def test_mark_links_flags_dead_and_unverified():
    result = {"cases": [{"case_key": "a", "headlines": [{"url": "https://real"}, {"url": "https://fake"}]},
                        {"case_key": "b", "headlines": [{"url": "https://fake"}]}],
              "judge_mentions": [{"summary": "s", "url": "https://fake"}]}
    verdict = {"https://real": "ok", "https://fake": "dead"}
    with patch.object(grok, "verify_url", side_effect=verdict.get):
        out = grok.mark_links(result)
    assert out["cases"][0]["verified"] is True and out["cases"][0]["dead_links"] == 1
    assert out["cases"][1]["verified"] is False
    assert out["judge_mentions"][0]["link"] == "dead"
