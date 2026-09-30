"""Audit 2026-09-29: the Short's measured region must cover the brain edit's reach.

Of3WRJrWw0U:6925 shipped a 19 s Short: its region was [7709, 7850] (95 s before
the kept lines at ~7804) while payoff_editor._brain_cut may now offer lines from
BANGER_DEFAULTS["story_lookback_s"] before the opener. Words outside the region
keep raw caption times and no speaker, and _mumbled() drops their short lines,
so the widened brain could still not see the earlier exchange.
"""

from boydclips import payoff_editor as editor
from boydclips.pipeline import short_measured_region

CASE = {"start_s": 6925.0, "end_s": 9000.0}


def test_region_covers_brain_lookback():
    lo, hi = short_measured_region(CASE, offset=6900.0, src_len=2200.0, pre_start=7804.0,
                                   pre_end=7825.0, pcfg={"opener_lookback_s": 60.0}, brain_edit=True)
    back = float(editor.BANGER_DEFAULTS["story_lookback_s"])
    assert lo <= max(CASE["start_s"], 7804.0 - back)
    # the old hard-coded 95 s left the ~3-minutes-earlier exchange outside
    assert lo < 7804.0 - 180.0
    # _brain_cut's lookahead: opener + 480 s or the rule ending + 20 s
    assert hi >= min(CASE["end_s"], 7804.0 + 480.0)


def test_region_still_clamped_to_case_and_source():
    lo, hi = short_measured_region(CASE, offset=7500.0, src_len=600.0, pre_start=7804.0,
                                   pre_end=7825.0, pcfg={}, brain_edit=True)
    assert lo == 7500.0                  # never before the downloaded source
    assert hi == 8100.0                  # never past it
    lo, _hi = short_measured_region({"start_s": 7700.0, "end_s": 7900.0}, offset=6900.0, src_len=2200.0,
                                    pre_start=7804.0, pre_end=7825.0, pcfg={}, brain_edit=True)
    assert lo == 7700.0                  # never before the case (another defendant)


def test_rule_cut_region_unchanged_without_brain():
    lo, hi = short_measured_region(CASE, offset=6900.0, src_len=2200.0, pre_start=7804.0,
                                   pre_end=7825.0, pcfg={"opener_lookback_s": 60.0}, brain_edit=False)
    assert (lo, hi) == (7804.0 - 95.0, 7825.0 + 15.0)
