"""Sync-offset and length-scale calibrations (CONCEPT 4.4).

* Sync offset: the same feature measured forward and backward; see
  :func:`oct_ui.core.correlation.estimate_sync_offset` for the arithmetic.
* Length scale: with the 632.8 nm alignment laser the fringe period in stage displacement is
  ``lambda / 2 = 316.4 nm``. The period measured in reported stage micrometres gives the scale
  ``true / reported`` displacement; the local period along the travel shows the uniformity.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar

from oct_ui.core.analysis import detect_peaks, refine_peak
from oct_ui.core.correlation import estimate_sync_offset

LASER_WAVELENGTH_NM = 632.8
_BAND_REL = 0.25  # search band around the expected fringe frequency
_GRID_POINTS = 801
_MIN_FRINGES = 4.0  # a window must contain at least this many fringes
_MAX_CHUNK = 4_000_000  # elements of the complex phase matrix per chunk


@dataclass(frozen=True)
class SyncResult:
    z_fwd_um: float
    z_bwd_um: float
    velocity_um_s: float
    offset_ns: float


@dataclass(frozen=True)
class LengthScaleResult:
    wavelength_nm: float
    period_nm: float  # measured fringe period per reported stage um
    expected_period_nm: float  # lambda / 2
    scale: float  # expected / measured = true displacement per reported displacement
    n_fringes: float
    span_um: float
    local_z_um: np.ndarray  # window centres
    local_period_nm: np.ndarray
    uniformity_rel: float  # std / mean of the local period (NaN if too few windows)

    @property
    def deviation_rel(self) -> float:
        return self.scale - 1.0


def strongest_peak_um(
    z_um: np.ndarray, envelope: np.ndarray, min_distance_um: float = 20.0, min_contrast: float = 3.0
) -> float:
    """Position of the strongest envelope peak (Gaussian-fit centre, parabolic fallback).

    Raises ``ValueError`` if the envelope has no distinct peak (maximum below ``min_contrast``
    times the median, i.e. noise only).
    """
    z = np.asarray(z_um, dtype=np.float64)
    env = np.asarray(envelope, dtype=np.float64)
    if len(z) < 3 or not np.isfinite(env).any():
        raise ValueError("no envelope peak found")
    if np.nanmax(env) < min_contrast * np.nanmedian(env):
        raise ValueError("no distinct envelope peak (noise only)")
    peaks = detect_peaks(z, env, min_distance_um=min_distance_um, rel_height=0.1)
    if peaks:
        return max(peaks, key=lambda p: p.amplitude).position_um
    return refine_peak(z, np.nan_to_num(env), int(np.nanargmax(env)))[0]


def sync_offset_from_peaks(z_fwd_um: float, z_bwd_um: float, velocity_um_s: float) -> SyncResult:
    return SyncResult(
        z_fwd_um, z_bwd_um, velocity_um_s, estimate_sync_offset(z_fwd_um, z_bwd_um, velocity_um_s)
    )


def _power(z: np.ndarray, y: np.ndarray, freqs: np.ndarray) -> np.ndarray:
    """Windowed periodogram ``|sum y w exp(-2 pi i f z)|^2`` at ``freqs`` (cycles per um)."""
    out = np.empty(len(freqs))
    step = max(1, _MAX_CHUNK // max(len(z), 1))
    for i in range(0, len(freqs), step):
        f = freqs[i : i + step]
        out[i : i + step] = np.abs(np.exp(-2j * np.pi * np.outer(f, z)) @ y) ** 2
    return out


def fit_fringe_frequency(
    z_um: np.ndarray, signal: np.ndarray, f_hint: float | None = None, band_rel: float = _BAND_REL
) -> float:
    """Fringe frequency (cycles per um) of an interferogram sampled at positions ``z_um``.

    Maximum of the Hann-windowed periodogram within ``f_hint * (1 +/- band_rel)`` (default
    hint: 1 cycle per 316.4 nm), refined by a bounded one-dimensional optimisation.
    """
    z = np.asarray(z_um, dtype=np.float64)
    y = np.asarray(signal, dtype=np.float64)
    ok = np.isfinite(z) & np.isfinite(y)
    order = np.argsort(z[ok], kind="stable")
    z, y = z[ok][order], y[ok][order]
    if len(z) < 8:
        raise ValueError("too few samples for a fringe frequency")
    f0 = f_hint if f_hint is not None else 2.0 / (LASER_WAVELENGTH_NM * 1e-3)
    y = (y - y.mean()) * np.hanning(len(y))
    z = z - z[0]
    lo, hi = f0 * (1.0 - band_rel), f0 * (1.0 + band_rel)
    grid = np.linspace(lo, hi, _GRID_POINTS)
    k = int(np.argmax(_power(z, y, grid)))
    res = minimize_scalar(
        lambda f: -_power(z, y, np.array([f]))[0],
        bounds=(grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]),
        method="bounded",
        options={"xatol": 1e-9 * f0},
    )
    return float(res.x)


def measure_length_scale(
    z_um: np.ndarray,
    signal: np.ndarray,
    wavelength_nm: float = LASER_WAVELENGTH_NM,
    window_um: float = 10.0,
    min_window_samples: int = 40,
) -> LengthScaleResult:
    """Length scale from a laser interferogram on the measured positions.

    ``signal`` should be DC-free (processed signal). The global period comes from the whole
    trace, the local period from sliding windows of ``window_um`` (50 % overlap).
    """
    z = np.asarray(z_um, dtype=np.float64)
    y = np.asarray(signal, dtype=np.float64)
    ok = np.isfinite(z) & np.isfinite(y)
    order = np.argsort(z[ok], kind="stable")
    z, y = z[ok][order], y[ok][order]
    span = float(z[-1] - z[0]) if len(z) else 0.0
    f_nominal = 2.0 / (wavelength_nm * 1e-3)
    if span * f_nominal < _MIN_FRINGES:
        raise ValueError("range too short for a fringe-period measurement")
    f_global = fit_fringe_frequency(z, y, f_nominal)
    period_nm = 1e3 / f_global
    expected_nm = 0.5 * wavelength_nm
    centres: list[float] = []
    periods: list[float] = []
    window = max(window_um, _MIN_FRINGES / f_nominal)
    start = z[0]
    while start + window <= z[-1] + 1e-9:
        sel = (z >= start) & (z <= start + window)
        if sel.sum() >= min_window_samples:
            f_loc = fit_fringe_frequency(z[sel], y[sel], f_global, band_rel=0.05)
            centres.append(start + 0.5 * window)
            periods.append(1e3 / f_loc)
        start += 0.5 * window
    local = np.asarray(periods)
    uniformity = float(np.std(local) / np.mean(local)) if len(local) >= 3 else float("nan")
    return LengthScaleResult(
        wavelength_nm=wavelength_nm,
        period_nm=period_nm,
        expected_period_nm=expected_nm,
        scale=expected_nm / period_nm,
        n_fringes=span * f_global,
        span_um=span,
        local_z_um=np.asarray(centres),
        local_period_nm=local,
        uniformity_rel=uniformity,
    )
