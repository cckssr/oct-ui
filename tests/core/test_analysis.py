from __future__ import annotations

import numpy as np
import pytest

from oct_ui.core.analysis import (
    centroid_wavelength,
    find_peaks_envelope,
    fit_gaussian,
    fwhm,
    group_index_eq66,
    group_index_eq67,
    refine_peak,
    spectral_bandwidth_fwhm,
    spectrum_from_interferogram,
    theoretical_coherence_length_um,
    wavelength_from_fringe_count,
)


def test_peak_separation_and_fwhm_from_simulated_envelope(a_scan, a_scan_envelope, world):
    z, _ = a_scan
    peaks = find_peaks_envelope(z, a_scan_envelope, min_distance_um=50.0, rel_height=0.1)
    assert len(peaks) == 2
    for p in peaks:
        width = fwhm(z, a_scan_envelope, p)
        assert width == pytest.approx(world.coherence_length_um, rel=0.1)
    z_peaks = [refine_peak(z, a_scan_envelope, p)[0] for p in peaks]
    assert z_peaks[1] - z_peaks[0] == pytest.approx(263.5, abs=0.1)


def test_gaussian_fit_gives_coherence_length(a_scan, a_scan_envelope, world):
    z, _ = a_scan
    peak = int(np.argmax(a_scan_envelope[: len(z) // 2]))
    fit = fit_gaussian(z, a_scan_envelope, peak, window_um=8.0)
    assert fit.fwhm_um == pytest.approx(world.coherence_length_um, rel=0.1)
    assert fit.center_um == pytest.approx(12_000.0, abs=0.1)


def test_fwhm_linear_interpolation_on_gaussian():
    z = np.linspace(-5, 5, 101)
    env = np.exp(-4 * np.log(2) * z**2 / 2.0**2)
    assert fwhm(z, env, 50) == pytest.approx(2.0, rel=5e-3)
    assert np.isnan(fwhm(z, np.ones_like(z), 50))  # never falls below half maximum


def test_refine_peak_parabola():
    z = np.linspace(0, 10, 11)
    env = -((z - 4.3) ** 2)
    assert refine_peak(z, env, 4)[0] == pytest.approx(4.3)
    assert refine_peak(z, env, 0)[0] == 0.0


def test_spectrum_centroid_and_coherence_length(a_scan, world):
    z, signal = a_scan
    wl, power = spectrum_from_interferogram(z, signal, center_um=12_000.0, window_um=30.0)
    assert np.all(np.diff(wl) > 0)
    assert centroid_wavelength(wl, power) == pytest.approx(600.0, abs=6.0)
    bandwidth = spectral_bandwidth_fwhm(wl, power)
    theory = theoretical_coherence_length_um(world.center_wavelength_nm, bandwidth)
    assert theory == pytest.approx(world.coherence_length_um, rel=0.1)


def test_spectrum_resamples_nonuniform_input():
    rng = np.random.default_rng(0)
    z = np.arange(1200) * 0.035 + rng.uniform(-0.008, 0.008, 1200)
    env = np.exp(-4 * np.log(2) * (z - 21) ** 2 / 1.5**2)
    wl, power = spectrum_from_interferogram(z, env * np.cos(4 * np.pi * z / 0.55))
    assert centroid_wavelength(wl, power) == pytest.approx(550.0, abs=8.0)


def test_theoretical_coherence_length_values():
    # Gaussian source: 106 nm FWHM at 600 nm -> 1.5 um envelope FWHM in stage displacement
    assert theoretical_coherence_length_um(600.0, 105.9) == pytest.approx(1.5, rel=0.01)
    assert theoretical_coherence_length_um(850.0, 50.0) == pytest.approx(6.37, rel=0.01)


def test_wavelength_from_fringe_count():
    assert wavelength_from_fringe_count(26.6, 100) == pytest.approx(532.0)


def test_group_index_equations():
    assert group_index_eq66(263.5, 170.0) == pytest.approx(1.55)
    # glass 170 um (n_G = 1.55) on a slide with a 20 um air gap: z_1 = s_G + s_A = 190 um
    assert group_index_eq67(263.5, 190.0, 20.0) == pytest.approx(1.55)


def test_detect_peaks_finds_both_interfaces_with_coherence_length(a_scan, a_scan_envelope):
    from oct_ui.core.analysis import detect_peaks, optical_to_geometric_um

    z, _ = a_scan
    peaks = detect_peaks(z, a_scan_envelope, min_distance_um=20.0)
    assert [round(p.position_um) for p in peaks] == [12_000, 12_264]
    assert all(1.0 < p.fwhm_um < 2.2 for p in peaks)
    assert peaks[1].position_um - peaks[0].position_um == pytest.approx(263.5, abs=0.3)
    assert optical_to_geometric_um(263.5, 1.55) == pytest.approx(170.0)


def test_detect_peaks_on_flat_or_tiny_input_is_empty():
    from oct_ui.core.analysis import detect_peaks

    assert detect_peaks(np.arange(3.0), np.ones(3)) == []
