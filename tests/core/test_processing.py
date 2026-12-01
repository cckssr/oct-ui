from __future__ import annotations

import numpy as np
import pytest
from conftest import PIXEL_IN_ROI, ROI, STEP_UM
from synth_data import render_frames

from oct_ui.core.analysis import find_peaks_envelope, refine_peak
from oct_ui.core.models import Roi, StripOrientation
from oct_ui.core.processing import (
    envelope_five_step,
    envelope_hilbert,
    envelope_lsq,
    mosaic_to_mono,
    reduce_a_scan,
    reduce_b_scan,
    remove_background,
    resample_uniform,
    to_display_8bit,
    to_log,
)
from oct_ui.core.simulation import interference_intensity

REFLECTORS_UM = (12_000.0, 12_263.5)
TILT_SHIFT_UM = 0.004 * 8.0  # mean ROI x offset 8 px from the sensor-centre column


def _peaks(z, env):
    idx = find_peaks_envelope(z, env, min_distance_um=50.0)
    return np.array([refine_peak(z, env, i)[0] for i in idx])


def test_hilbert_envelope_peaks_at_reflectors(a_scan, a_scan_envelope):
    z, _ = a_scan
    peaks = _peaks(z, a_scan_envelope)
    assert len(peaks) == 2
    np.testing.assert_allclose(peaks, np.array(REFLECTORS_UM) + TILT_SHIFT_UM, atol=0.1)
    assert peaks[1] - peaks[0] == pytest.approx(263.5, abs=0.1)


def test_lsq_envelope_peaks_with_measured_z(a_scan, world):
    z, _ = a_scan
    z_jit = z + np.random.default_rng(3).normal(0.0, 0.01, z.size)  # non-uniform positions
    frames = render_frames(world, z_jit, ROI, seed=4)
    signal = remove_background(reduce_a_scan(frames, PIXEL_IN_ROI, region=None), z_jit, 3.0)
    env = envelope_lsq(z_jit, signal, world.center_wavelength_nm, window_frames=6)
    assert env.shape == signal.shape
    np.testing.assert_allclose(
        _peaks(z_jit, env), np.array(REFLECTORS_UM) + TILT_SHIFT_UM, atol=0.1
    )


def test_lsq_beats_five_step_at_three_counts(world):
    """Phase step 104.9 deg: the five-step amplitude is scaled by sin^2(d) = 0.934."""
    z = 11_996.0 + np.arange(200) * STEP_UM
    roi = Roi(660, 512, 660, 512)
    intensity = np.array([interference_intensity(world, float(zz), roi)[0, 0] for zz in z])
    signal = intensity - intensity.mean()
    true_peak = 2.0 * np.sqrt(world.reference_reflectivity * world.reflectors[0].reflectivity)

    lsq = envelope_lsq(z, signal, world.center_wavelength_nm, window_frames=6)
    five = envelope_five_step(signal)
    d = np.deg2rad(720.0 * STEP_UM * 1e3 / world.center_wavelength_nm)
    assert np.nanmax(five) / np.nanmax(lsq) == pytest.approx(np.sin(d) ** 2, rel=0.03)
    assert abs(np.nanmax(lsq) / true_peak - 1.0) < 0.05
    assert abs(np.nanmax(five) / true_peak - 1.0) > 0.05


def test_five_step_exact_at_quarter_wave():
    frames = 5.0 + 2.0 * np.cos(0.7 + np.arange(40) * np.pi / 2)
    env = envelope_five_step(frames)
    assert np.isnan(env[:2]).all() and np.isnan(env[-2:]).all()
    np.testing.assert_allclose(env[2:-2], 2.0, rtol=1e-9)
    np.testing.assert_allclose(envelope_five_step(frames, scale=1.0)[2:-2], 4.0, rtol=1e-9)


def test_lsq_and_hilbert_agree_on_synthetic_fringes():
    z = np.arange(2000) * 0.1
    env_true = np.exp(-4 * np.log(2) * (z - 100) ** 2 / 4.0**2)
    signal = 3.0 + env_true * np.cos(4 * np.pi * z / 0.6)
    lsq = envelope_lsq(z, signal, 600.0, window_frames=10)
    hil = envelope_hilbert(signal - 3.0, 0.1, 600.0)
    np.testing.assert_allclose(lsq[100:1900], env_true[100:1900], atol=0.05)
    np.testing.assert_allclose(hil[100:1900], env_true[100:1900], atol=0.05)


def test_lsq_vectorised_columns_match_loop():
    rng = np.random.default_rng(0)
    z = np.arange(300) * STEP_UM
    sig = rng.normal(size=(300, 5)) + np.cos(4 * np.pi * z / 0.6)[:, None] * np.arange(1, 6)
    full = envelope_lsq(z, sig, 600.0, window_frames=8)
    for col in range(5):
        np.testing.assert_allclose(full[:, col], envelope_lsq(z, sig[:, col], 600.0, 8), atol=1e-9)


def test_b_scan_peaks_follow_tilt(world):
    z = 12_255.0 + np.arange(230) * STEP_UM
    roi = Roi(0, 508, 1279, 515)
    frames = render_frames(world, z, roi, exposure_ms=2.0)
    lines = reduce_b_scan(frames, StripOrientation.HORIZONTAL)
    assert lines.shape == (230, 1280)
    env = envelope_lsq(z, remove_background(lines, z, 3.0), world.center_wavelength_nm, 6)
    cols = np.arange(200, 1100, 25)
    peaks = np.array([refine_peak(z, env[:, c], int(np.argmax(env[:, c])))[0] for c in cols])
    expected = 12_263.5 + 0.004 * (cols - 0.5 * (world.sensor_width - 1))
    assert np.percentile(np.abs(peaks - expected), 95) < 0.1


def test_remove_background_moving_average_and_savgol():
    z = np.arange(1000) * 0.1
    trend = 50 + 0.2 * z
    fringes = np.cos(4 * np.pi * z / 0.6)
    for kwargs in ({}, {"polyorder": 2}):
        out = remove_background(trend + fringes, z, 3.0, **kwargs)
        np.testing.assert_allclose(out[50:-50], fringes[50:-50], atol=0.2)
    # arrays along axis 0
    two_d = remove_background(np.stack([trend, trend], axis=1), z, 3.0)
    assert two_d.shape == (1000, 2)


def test_resample_uniform_1d_and_2d():
    rng = np.random.default_rng(1)
    z = np.sort(rng.uniform(0, 10, 400))[::-1].copy()  # unsorted (descending)
    z[5] = np.nan
    values = np.stack([2 * z + 1, -z], axis=1)
    grid, out = resample_uniform(z, values, 0.05)
    assert out.shape == (grid.size, 2)
    np.testing.assert_allclose(np.diff(grid), 0.05)
    np.testing.assert_allclose(out[:, 0], 2 * grid + 1, atol=1e-9)
    grid1, out1 = resample_uniform(z, 2 * z + 1, 0.05)
    np.testing.assert_allclose(out1, 2 * grid1 + 1, atol=1e-9)


def test_resample_uniform_duplicates_and_too_few():
    z = np.array([0.0, 1.0, 1.0, 2.0])
    grid, out = resample_uniform(z, z, 0.5)
    np.testing.assert_allclose(out, grid)
    with pytest.raises(ValueError):
        resample_uniform(np.array([1.0]), np.array([1.0]), 0.1)


def test_log_and_display_scaling():
    db_values = to_log(np.array([1.0, 0.1, 0.0]), floor=1e-3)
    assert db_values.tolist() == pytest.approx([0.0, -20.0, -60.0])
    img = to_display_8bit(np.array([0.0, 0.5, 1.0, 2.0]), 0.0, 1.0)
    assert img.dtype == np.uint8 and img.tolist() == [0, 128, 255, 255]
    db = to_display_8bit(np.array([1e-3, 1.0]), -60.0, 0.0, log=True)
    assert db.tolist() == [0, 255]
    assert to_display_8bit(np.ones(3), 1.0, 1.0).tolist() == [0, 0, 0]


def test_reductions():
    frames = np.arange(2 * 4 * 6, dtype=np.uint16).reshape(2, 4, 6)
    assert reduce_a_scan(frames, (2, 1), region=1).tolist() == frames[:, 1, 2].tolist()
    box = reduce_a_scan(frames, (2, 1), region=3)
    np.testing.assert_allclose(box, frames[:, 0:3, 1:4].mean((1, 2)))
    corner = reduce_a_scan(frames, (0, 0), region=3)  # clipped at the border
    np.testing.assert_allclose(corner, frames[:, 0:2, 0:2].mean((1, 2)))
    np.testing.assert_allclose(reduce_a_scan(frames, (0, 0), region=None), frames.mean((1, 2)))
    assert reduce_b_scan(frames, StripOrientation.HORIZONTAL).shape == (2, 6)
    assert reduce_b_scan(frames, StripOrientation.VERTICAL).shape == (2, 4)


def test_a_scan_fixture_geometry():
    assert ROI.shape == (16, 16) and PIXEL_IN_ROI == (8, 8)


def test_mosaic_to_mono_removes_the_bayer_checkerboard_for_every_phase():
    for dy in (0, 1):
        for dx in (0, 1):
            mosaic = np.zeros((8, 10), dtype=np.uint16)
            mosaic[dy::2, dx::2] = 100
            mosaic[1 - dy :: 2, 1 - dx :: 2] = 500
            mosaic[dy::2, 1 - dx :: 2] = 300
            mosaic[1 - dy :: 2, dx::2] = 300
            mono = mosaic_to_mono(mosaic)
            assert mono.shape == mosaic.shape and mono.dtype == mosaic.dtype
            assert np.all(mono[:-1, :-1] == 300)
