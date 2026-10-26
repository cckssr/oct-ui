"""Envelope, spectrum and material analysis (CONCEPT 6).

Convention: a stage displacement ``dz`` changes the optical path difference by
``2 dz``. Envelope widths and peak separations measured in stage displacement are
therefore half of the corresponding OPD values.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import fft as sp_fft
from scipy.optimize import curve_fit
from scipy.signal import find_peaks

from oct_ui.core.processing import resample_uniform

_FWHM_PER_SIGMA = 2.0 * np.sqrt(2.0 * np.log(2.0))
_LN2 = np.log(2.0)


@dataclass(frozen=True)
class GaussianFit:
    amplitude: float
    center_um: float
    sigma_um: float
    offset: float

    @property
    def fwhm_um(self) -> float:
        """Envelope FWHM in stage displacement = coherence length (see module docstring)."""
        return float(_FWHM_PER_SIGMA * abs(self.sigma_um))


def _median_step(z: np.ndarray) -> float:
    return float(np.median(np.abs(np.diff(z))))


def find_peaks_envelope(
    z: np.ndarray, env: np.ndarray, min_distance_um: float, rel_height: float = 0.1
) -> np.ndarray:
    """Indices of envelope maxima above ``rel_height * max(env)``, ``min_distance_um`` apart."""
    distance = max(1, round(min_distance_um / _median_step(z)))
    peaks, _ = find_peaks(env, height=rel_height * np.nanmax(env), distance=distance)
    return peaks


def refine_peak(z: np.ndarray, env: np.ndarray, peak_index: int) -> tuple[float, float]:
    """Three-point parabolic peak position and height around ``peak_index``."""
    i = int(peak_index)
    if i <= 0 or i >= len(z) - 1:
        return float(z[i]), float(env[i])
    y0, y1, y2 = env[i - 1], env[i], env[i + 1]
    denom = y0 - 2.0 * y1 + y2
    if denom == 0:
        return float(z[i]), float(y1)
    delta = 0.5 * (y0 - y2) / denom
    return float(z[i] + delta * (z[i + 1] - z[i - 1]) / 2.0), float(y1 - 0.25 * (y0 - y2) * delta)


def _half_crossing(z: np.ndarray, env: np.ndarray, start: int, step: int, level: float) -> float:
    i = start
    while 0 <= i + step < len(env):
        if env[i + step] <= level:
            a, b = env[i], env[i + step]
            frac = (a - level) / (a - b) if a != b else 0.0
            return float(z[i] + frac * (z[i + step] - z[i]))
        i += step
    return float("nan")


def fwhm(z: np.ndarray, env: np.ndarray, peak_index: int, baseline: float = 0.0) -> float:
    """Full width at half maximum around a peak (linear interpolation); NaN if cut off."""
    level = baseline + 0.5 * (env[peak_index] - baseline)
    left = _half_crossing(z, env, peak_index, -1, level)
    right = _half_crossing(z, env, peak_index, +1, level)
    return abs(right - left)


def _gauss(z: np.ndarray, amp: float, center: float, sigma: float, offset: float) -> np.ndarray:
    return amp * np.exp(-0.5 * ((z - center) / sigma) ** 2) + offset


def fit_gaussian(z: np.ndarray, env: np.ndarray, around_peak: int, window_um: float) -> GaussianFit:
    """Gaussian + offset fit within ``+/- window_um / 2`` of the peak.

    ``.fwhm_um`` of the result is the coherence length.
    """
    zc = float(z[around_peak])
    sel = np.abs(z - zc) <= 0.5 * window_um
    zs, ys = np.asarray(z)[sel], np.asarray(env)[sel]
    width0 = max(fwhm(z, env, around_peak), _median_step(z))
    p0 = (float(env[around_peak] - ys.min()), zc, width0 / _FWHM_PER_SIGMA, float(ys.min()))
    popt, _ = curve_fit(_gauss, zs, ys, p0=p0, maxfev=2000)
    return GaussianFit(*(float(p) for p in popt))


def spectrum_from_interferogram(
    z_um: np.ndarray,
    signal: np.ndarray,
    center_um: float | None = None,
    window_um: float | None = None,
    zero_pad_factor: int = 4,
    wavelength_range_nm: tuple[float, float] = (300.0, 1500.0),
) -> tuple[np.ndarray, np.ndarray]:
    """Source spectrum from one interferogram burst (Fourier-transform spectroscopy).

    The signal is resampled to a uniform grid if needed, optionally cropped to
    ``center_um +/- window_um / 2`` (default centre: strongest sample; use this to
    isolate a single reflector), Hann-windowed and zero-padded. A fringe frequency ``f``
    (cycles per stage-um) corresponds to ``lambda = 2 / f``. Returns ascending
    wavelengths in nm and the source spectral density per wavelength (the interferogram
    is linear in the source spectrum, so the FFT magnitude is used, not its square).
    """
    z = np.asarray(z_um, dtype=np.float64)
    y = np.asarray(signal, dtype=np.float64)
    dz = np.diff(z)
    step = float(np.median(np.abs(dz)))
    if np.any(dz <= 0) or np.ptp(np.abs(dz)) > 1e-3 * step:
        z, y = resample_uniform(z, y, step)
    y = y - y.mean()
    if window_um is not None:
        centre = center_um if center_um is not None else float(z[np.argmax(np.abs(y))])
        sel = np.abs(z - centre) <= 0.5 * window_um
        y = y[sel]
        y = y - y.mean()
    y = y * np.hanning(len(y))
    nfft = sp_fft.next_fast_len(zero_pad_factor * len(y))
    freqs = sp_fft.rfftfreq(nfft, d=step)[1:]
    spectrum_f = np.abs(sp_fft.rfft(y, nfft)[1:])  # FT of the fringe term is linear in S
    wavelength_nm = 2.0 / freqs * 1e3
    density = spectrum_f * freqs**2 / 2.0  # per-frequency -> per-wavelength density
    lo, hi = wavelength_range_nm
    keep = (wavelength_nm >= lo) & (wavelength_nm <= hi)
    return wavelength_nm[keep][::-1], density[keep][::-1]


def centroid_wavelength(wavelength_nm: np.ndarray, power: np.ndarray) -> float:
    num = np.trapezoid(wavelength_nm * power, wavelength_nm)
    return float(num / np.trapezoid(power, wavelength_nm))


def spectral_bandwidth_fwhm(wavelength_nm: np.ndarray, power: np.ndarray) -> float:
    """FWHM (nm) of the main spectral peak by linear interpolation of the half-maximum crossings."""
    peak = int(np.argmax(power))
    level = 0.5 * power[peak]
    left = _half_crossing(wavelength_nm, power, peak, -1, level)
    right = _half_crossing(wavelength_nm, power, peak, +1, level)
    return abs(right - left)


def theoretical_coherence_length_um(center_wavelength_nm: float, bandwidth_fwhm_nm: float) -> float:
    """Gaussian-source envelope FWHM ``(2 ln2 / pi) lambda0^2 / d_lambda`` in um.

    The envelope of the interferogram has an OPD FWHM of ``(4 ln2 / pi) lambda0^2 /
    d_lambda``; since the OPD changes by 2 per unit of stage displacement, the FWHM in
    *stage displacement* (what is measured here, and the OCT axial resolution) is
    ``(2 ln2 / pi) lambda0^2 / d_lambda``.
    """
    return float(2.0 * _LN2 / np.pi * center_wavelength_nm**2 / bandwidth_fwhm_nm * 1e-3)


def wavelength_from_fringe_count(distance_um: float, n_fringes: float) -> float:
    """Wavelength (nm) from ``N`` fringes over a stage distance ``x``: ``lambda = 2 x / N``."""
    return 2.0 * distance_um / n_fringes * 1e3


def group_index_eq66(optical_um: float, geometric_um: float) -> float:
    """Group index of a layer, EDU-OCT manual Eq. 66: ``n_G = z_G / s_G``.

    ``z_G`` is the optical thickness read from the OCT peak spacing, ``s_G`` the
    mechanical thickness.
    """
    return optical_um / geometric_um


def group_index_eq67(z_g_um: float, z_1_um: float, z_a_um: float) -> float:
    """Group index without the mechanical thickness, manual Eq. 67: ``n_G ~ z_G / (z_1 - z_A)``.

    ``z_1 = s_G + s_A`` is the distance between the outer interfaces, ``z_A`` the
    optical thickness of the air gap (``s_A ~ z_A`` since n_air ~ 1).
    """
    return z_g_um / (z_1_um - z_a_um)


@dataclass(frozen=True)
class PeakInfo:
    """One envelope peak: Gaussian-fit centre and FWHM (= coherence length)."""

    position_um: float
    amplitude: float
    fwhm_um: float  # NaN if neither the fit nor the half-maximum crossings work


def detect_peaks(
    z: np.ndarray,
    env: np.ndarray,
    min_distance_um: float = 20.0,
    rel_height: float = 0.1,
    max_peaks: int = 8,
) -> list[PeakInfo]:
    """Peaks of an envelope sorted by position, each refined with a Gaussian fit.

    The fit window is four times the half-maximum width of the peak (``min_distance_um``
    is the minimum peak separation); if the fit fails the parabolic refinement and the
    half-maximum width are used.
    """
    z = np.asarray(z, dtype=np.float64)
    env = np.asarray(env, dtype=np.float64)
    if len(z) < 5 or not np.isfinite(env).any():
        return []
    peaks = find_peaks_envelope(z, np.nan_to_num(env), min_distance_um, rel_height)
    peaks = peaks[np.argsort(env[peaks])[::-1][:max_peaks]]
    found: list[PeakInfo] = []
    for i in sorted(int(p) for p in peaks):
        width = fwhm(z, env, i)
        window = 4.0 * width if np.isfinite(width) else 20.0
        try:
            fit = fit_gaussian(z, env, i, max(window, 4.0 * _median_step(z)))
            if not (np.isfinite(fit.fwhm_um) and abs(fit.center_um - z[i]) < window):
                raise RuntimeError("implausible fit")
            found.append(PeakInfo(fit.center_um, fit.amplitude + fit.offset, fit.fwhm_um))
        except (RuntimeError, ValueError):
            pos, amp = refine_peak(z, env, i)
            found.append(PeakInfo(pos, amp, float(width)))
    return found


def optical_to_geometric_um(optical_um: float, group_index: float) -> float:
    """Geometric thickness from a stage distance (optical thickness) and the group index."""
    return optical_um / group_index
