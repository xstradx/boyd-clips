"""A banger that starts just before the case's recorded start widens the window instead of
being refused (oL6lV6gCyOc:5182, 2026-09-29 audit: banger 86 s before the window)."""
from boydclips.pipeline import widen_to_banger


def test_a_banger_86s_before_the_window_widens_it():
    w, n = widen_to_banger([(5182.0, 5600.0)], {"start_s": 5096.0}, 150.0)
    assert w[0] == (5091.0, 5600.0) and round(n) == 91


def test_controls_inside_far_or_missing_leave_it():
    assert widen_to_banger([(100.0, 200.0)], {"start_s": 120.0}) == ([(100.0, 200.0)], 0.0)      # inside
    assert widen_to_banger([(1000.0, 1200.0)], {"start_s": 500.0})[1] == 0.0                       # too far
    assert widen_to_banger([(100.0, 200.0)], None)[1] == 0.0


def test_only_the_first_sitting_moves():
    w, _ = widen_to_banger([(300.0, 400.0), (900.0, 950.0)], {"start_s": 250.0})
    assert w == [(245.0, 400.0), (900.0, 950.0)]
