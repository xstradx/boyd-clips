"""Reproduce the viral_*.log packaging crashes (2026-10-20): word-count limits
now warn and trim instead of raising, so one long field no longer kills a run."""
import logging

import pytest

from boydclips import locked_packaging as locked

TEXT = ("Why did you never report to your probation officer? I revoke your probation. "
        "I sentence you to eight months in the Bexar County state jail.")


def test_long_outcome_is_trimmed_not_raised(caplog):
    # viral_X4fifbLpvYs_6893.log: "packaging: outcome must contain 2-6 words"
    fields = {"violation": "never reporting", "outcome": "eight months in the Bexar County state jail",
              "hook_line": "Why did you never report"}
    with caplog.at_level(logging.WARNING):
        pkg = locked.build(fields, TEXT)
    assert pkg["fields"]["outcome"] == "eight months in the Bexar County"
    assert any("outcome had 8 words" in w for w in pkg["packaging_warnings"])
    assert "trimmed" in caplog.text


def test_long_violation_is_trimmed_not_raised():
    # viral_Vh8fUoWofxs_7700.log: "packaging: violation must contain 2-4 words"
    fields = {"violation": "never reporting to probation officer", "outcome": "eight months",
              "hook_line": "Why did you never report"}
    pkg = locked.build(fields, TEXT)
    assert pkg["fields"]["violation"] == "never reporting to probation"
    assert any("violation had 5 words" in w for w in pkg["packaging_warnings"])


def test_short_field_warns_with_suggestion():
    clean = {"violation": "absconding", "outcome": "eight months", "hook_line": "why did you"}
    warnings = locked.fit_word_counts(clean, quoted=False)
    assert clean["violation"] == "absconding"
    assert any("suggested 2-4" in w for w in warnings)


def test_empty_field_still_raises():
    with pytest.raises(ValueError, match="violation is empty"):
        locked.fit_word_counts({"violation": " ", "outcome": "x y", "hook_line": "a b"}, quoted=False)


def test_in_range_fields_have_no_warnings():
    pkg = locked.build({"violation": "never reporting", "outcome": "eight months",
                        "hook_line": "Why did you never report"}, TEXT)
    assert pkg["packaging_warnings"] == []
