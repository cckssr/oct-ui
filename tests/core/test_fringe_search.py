from __future__ import annotations

import numpy as np
import pytest

from oct_ui.core.fringe_search import (
    FringeSearchParams,
    locate_fringe,
    modulation_profile,
    plan_fringe_search,
)
from oct_ui.core.models import CameraLimits
from oct_ui.core.scan_planning import contrast_factor


def _trace(
    center=12_000.0,
    step=0.5,
    half=300.0,
    noise=1.5,
    amp=8.0,
    coherence=1.5,
    seed=0,
    phase_jitter=0.0,
):
    rng = np.random.default_rng(seed)
    z = np.arange(center - half, center + half, step) + rng.normal(
        0, phase_jitter, int(2 * half / step)
    )
    env = np.exp(-4 * np.log(2) * ((z - center) / coherence) ** 2)
    y = (
        100
        + 0.01 * (z - center)
        + amp * env * np.cos(4 * np.pi * z / 0.6)
        + rng.normal(0, noise, len(z))
    )
    return z, y


def test_locate_finds_the_burst_despite_undersampled_fringes():
    z, y = _trace()
    find = locate_fringe(z, y)
    assert find.found and find.snr > 3.0
    assert find.position_um == pytest.approx(12_000.0, abs=0.7)


def test_fine_pass_resolves_the_centre_to_a_fraction_of_the_envelope():
    z, y = _trace(step=0.05, half=20.0, seed=3)
    find = locate_fringe(z, y, window_um=0.6)
    assert find.position_um == pytest.approx(12_000.0, abs=0.15)


def test_noise_only_is_not_found():
    z, y = _trace(amp=0.0, seed=4)
    find = locate_fringe(z, y)
    assert not find.found and np.isnan(find.position_um)
    assert find.snr < 3.0


def test_works_in_descending_order_and_with_slow_background():
    z, y = _trace(seed=5)
    find = locate_fringe(z[::-1], y[::-1] + np.linspace(0, 50, len(y)))
    assert find.found and find.position_um == pytest.approx(12_000.0, abs=0.7)
    assert np.all(np.diff(find.z_um) > 0)


def test_too_few_samples_raise():
    with pytest.raises(ValueError):
        modulation_profile(np.arange(5.0), np.arange(5.0), 1.0)


def test_plan_keeps_the_contrast_and_resolves_the_envelope():
    limits = CameraLimits()
    plan = plan_fringe_search(limits, 16, exposure_ms=5.0)
    assert plan.contrast_factor > 0.5
    assert plan.fps <= 1000.0 and plan.exposure_ms < 5.0  # shortened
    assert plan.step_um == pytest.approx(0.5) and plan.velocity_um_s <= 2000.0
    assert plan.fine_step_um < 0.1 < plan.step_um  # fine pass: a fraction of a fringe
    assert contrast_factor(plan.velocity_um_s, plan.exposure_ms, 600.0) == plan.contrast_factor
    # a short requested exposure is kept
    short = plan_fringe_search(limits, 16, exposure_ms=0.1)
    assert short.exposure_ms == pytest.approx(0.1)
    # faster cameras and higher fps cap raise the coarse velocity, never above the limit
    fast = plan_fringe_search(limits, 16, 0.05, FringeSearchParams(fps_cap=5000.0, step_um=2.0))
    assert fast.velocity_um_s == 2000.0 and fast.contrast_factor > 0.5
