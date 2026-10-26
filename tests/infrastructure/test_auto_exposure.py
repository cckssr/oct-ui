from __future__ import annotations

from oct_ui.infrastructure.auto_exposure import auto_exposure_step

RANGE = (0.02, 1000.0)


def test_converged_inside_tolerance():
    new, done = auto_exposure_step(3.0, 0.7 * 1023, RANGE)
    assert done and new == 3.0


def test_scales_linearly():
    new, done = auto_exposure_step(2.0, 0.35 * 1023, RANGE)
    assert not done and abs(new - 4.0) < 1e-9


def test_saturated_halves():
    new, done = auto_exposure_step(8.0, 1023, RANGE)
    assert not done and new == 4.0


def test_clamped_to_range_reports_done_at_limit():
    new, done = auto_exposure_step(0.02, 1000, RANGE)
    assert new == 0.02 and done
    new, done = auto_exposure_step(900.0, 50, RANGE)
    assert new == 1000.0 and not done
