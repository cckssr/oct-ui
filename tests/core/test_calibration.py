from __future__ import annotations

import numpy as np
import pytest

from oct_ui.core.calibration import (
    LASER_WAVELENGTH_NM,
    fit_fringe_frequency,
    measure_length_scale,
    strongest_peak_um,
    sync_offset_from_peaks,
)
from oct_ui.core.correlation import apply_length_scale
from oct_ui.core.models import Calibration

LAMBDA_UM = LASER_WAVELENGTH_NM * 1e-3
PERIOD_NM = LASER_WAVELENGTH_NM / 2.0


def _laser_trace(scale=1.003, step_um=0.06, span_um=100.0, noise=2.0, jitter_um=0.008, seed=0):
    rng = np.random.default_rng(seed)
    z = np.arange(11_950.0, 11_950.0 + span_um, step_um)
    z_true = z * scale  # the stage really moves `scale` times the reported displacement
    envelope = np.exp(-4 * np.log(2) * ((z_true - 12_000.0) / 1000.0) ** 2)
    y = 8.0 * envelope * np.cos(4 * np.pi * z_true / LAMBDA_UM) + rng.normal(0, noise, len(z))
    return z + rng.normal(0, jitter_um, len(z)), y


@pytest.mark.parametrize("scale", [1.0, 1.003, 0.9965])
def test_length_scale_is_recovered_within_005_percent(scale):
    z, y = _laser_trace(scale=scale)
    result = measure_length_scale(z, y)
    assert result.scale == pytest.approx(scale, abs=5e-4)
    assert result.expected_period_nm == pytest.approx(PERIOD_NM)
    assert result.period_nm == pytest.approx(PERIOD_NM / scale, rel=5e-4)
    assert result.n_fringes == pytest.approx(100.0 / (PERIOD_NM / scale * 1e-3), rel=1e-3)


def test_local_period_shows_uniformity_and_a_velocity_error():
    z, y = _laser_trace(scale=1.0)
    flat = measure_length_scale(z, y)
    assert len(flat.local_z_um) >= 10 and flat.uniformity_rel < 1e-3
    # stage that is 1 % slow in the second half: the local period changes along the travel
    z_true = np.where(z < 12_000.0, z, 12_000.0 + 1.01 * (z - 12_000.0))
    y2 = 8.0 * np.cos(4 * np.pi * z_true / LAMBDA_UM)
    bent = measure_length_scale(z, y2)
    assert bent.uniformity_rel > 3e-3
    assert bent.local_period_nm[-1] < bent.local_period_nm[0]


def test_too_short_range_is_rejected():
    z = np.linspace(0, 0.5, 200)
    with pytest.raises(ValueError):
        measure_length_scale(z, np.cos(4 * np.pi * z / LAMBDA_UM))


def test_fringe_frequency_handles_unsorted_nan_input():
    z, y = _laser_trace()
    order = np.random.default_rng(1).permutation(len(z))
    y = y.copy()
    y[5] = np.nan
    f = fit_fringe_frequency(z[order], y[order])
    assert 1e3 / f == pytest.approx(PERIOD_NM / 1.003, rel=5e-4)


def test_strongest_peak_and_sync_offset_sign():
    z = np.linspace(11_990.0, 12_010.0, 2000)
    env = np.exp(-4 * np.log(2) * ((z - 12_000.2) / 1.5) ** 2)
    env += 0.4 * np.exp(-4 * np.log(2) * ((z - 12_005.0) / 1.5) ** 2)
    assert strongest_peak_um(z, env) == pytest.approx(12_000.2, abs=0.01)
    result = sync_offset_from_peaks(12_000.0, 12_000.3, 100.0)
    assert result.offset_ns == pytest.approx(1.5e6)  # (0.3 um) / (2 * 100 um/s)
    with pytest.raises(ValueError):
        strongest_peak_um(np.zeros(2), np.zeros(2))
    noise = np.abs(np.random.default_rng(0).normal(5.0, 1.0, 2000))
    with pytest.raises(ValueError):  # noise only: no distinct peak
        strongest_peak_um(z, noise)


def test_apply_length_scale_keeps_the_reference():
    z = np.array([100.0, 110.0, np.nan])
    out = apply_length_scale(z, 1.01, 100.0)
    assert out[0] == 100.0 and out[1] == pytest.approx(110.1) and np.isnan(out[2])
    assert apply_length_scale(z, 1.0, 100.0)[1] == 110.0


def test_calibration_dict_round_trip_and_defaults():
    cal = Calibration(-5e5, 1.002, "2026-10-26T10:00:00", "2026-10-27T09:00:00")
    assert cal.date == "2026-10-27T09:00:00"
    assert Calibration.from_dict(cal.to_dict()) == cal
    plain = Calibration.from_dict({"sync_offset_ns": 0.0, "length_scale": 1.0, "date": ""})
    assert plain == Calibration()
    dated = Calibration.from_dict({"length_scale": 1.001, "date": "2026-01-01"})
    assert dated.sync_date == dated.length_date == "2026-01-01"
