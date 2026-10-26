"""Automatic white-light fringe search (CONCEPT 5, "Fringe finder").

Pure logic only: planning of the sweep parameters and locating the position of maximum
modulation in a ``(z, signal)`` trace. The motion lives in ``infrastructure/acquisition.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.optimize import brentq

from oct_ui.core.models import CameraLimits
from oct_ui.core.scan_planning import MIN_VELOCITY_UM_S, contrast_factor

MAX_SEARCH_VELOCITY_UM_S = 2000.0
CONTRAST_MIN_SEARCH = 0.55  # sinc contrast kept during the sweep (margin over 0.5)
_READOUT_FRACTION = 0.9  # exposure <= this fraction of the frame period


@dataclass(frozen=True)
class FringeSearchParams:
    """Tunables of the search (defaults; ``config.json`` section ``fringe_search``)."""

    wavelength_nm: float = 600.0
    step_um: float = 0.5  # coarse pass: stage displacement per frame
    fine_step_um: float = 0.05  # fine pass
    fine_half_range_um: float = 20.0
    fps_cap: float = 1000.0
    max_velocity_um_s: float = MAX_SEARCH_VELOCITY_UM_S
    min_contrast: float = CONTRAST_MIN_SEARCH
    coarse_window_um: float = 2.0  # rms window of the modulation profile, coarse pass
    fine_window_um: float = 0.6
    min_snr: float = 3.0


@dataclass(frozen=True)
class FringeSearchPlan:
    """Sweep parameters of the coarse pass and the fine second pass."""

    fps: float
    exposure_ms: float
    velocity_um_s: float  # coarse pass
    step_um: float  # coarse stage displacement per frame
    contrast_factor: float  # fringe contrast kept at the coarse velocity
    fine_velocity_um_s: float
    fine_step_um: float
    fine_half_range_um: float


@dataclass(frozen=True)
class FringeFind:
    """Where the modulation of a trace is largest."""

    found: bool
    position_um: float  # NaN if nothing was found
    peak_modulation: float  # rms of the high-passed signal at the maximum (gray values)
    snr: float  # peak / median modulation (the median is the noise floor)
    z_um: np.ndarray  # sorted positions of the profile
    modulation: np.ndarray


def _max_exposure_ms(velocity_um_s: float, wavelength_nm: float, min_contrast: float) -> float:
    """Longest exposure keeping ``sinc(2 v T / lambda) >= min_contrast``."""
    x_max = brentq(lambda x: np.sinc(x) - min_contrast, 1e-6, 1.0)
    return float(x_max * wavelength_nm * 1e-3 / (2.0 * velocity_um_s) * 1e3)


def plan_fringe_search(
    limits: CameraLimits,
    roi_height: int,
    exposure_ms: float,
    params: FringeSearchParams | None = None,
) -> FringeSearchPlan:
    """Choose frame rate, exposure and velocities so that fringes are still resolved.

    The coarse pass moves ``step_um`` per frame (the white-light envelope is a few um wide,
    so every burst gets several frames); the exposure is the requested one, shortened to keep
    the sinc contrast factor above ``min_contrast`` and below the frame period. The fine pass
    moves ``fine_step_um`` per frame (a fraction of a fringe).
    """
    p = params or FringeSearchParams()
    fps = min(limits.max_fps(roi_height), p.fps_cap)
    velocity = min(p.max_velocity_um_s, p.step_um * fps)
    period_ms = 1e3 / fps
    t_max = min(
        _max_exposure_ms(velocity, p.wavelength_nm, p.min_contrast),
        _READOUT_FRACTION * (period_ms - limits.readout_overhead_us * 1e-3),
    )
    exposure = max(min(exposure_ms, t_max), limits.min_exposure_ms)
    return FringeSearchPlan(
        fps=fps,
        exposure_ms=exposure,
        velocity_um_s=velocity,
        step_um=velocity / fps,
        contrast_factor=contrast_factor(velocity, exposure, p.wavelength_nm),
        fine_velocity_um_s=max(p.fine_step_um * fps, MIN_VELOCITY_UM_S),
        fine_step_um=p.fine_step_um,
        fine_half_range_um=p.fine_half_range_um,
    )


def modulation_profile(
    z_um: np.ndarray, signal: np.ndarray, window_um: float
) -> tuple[np.ndarray, np.ndarray]:
    """Local rms of the high-passed signal along ascending ``z`` (the fringe modulation).

    The slow background is a running median over ~5 windows; the rms runs over
    ``window_um`` (at least 3 samples). Independent of the (undersampled) fringe phase.
    """
    z = np.asarray(z_um, dtype=np.float64)
    y = np.asarray(signal, dtype=np.float64)
    ok = np.isfinite(z) & np.isfinite(y)
    order = np.argsort(z[ok], kind="stable")
    z, y = z[ok][order], y[ok][order]
    if len(z) < 8:
        raise ValueError("too few samples for a modulation profile")
    step = float(np.median(np.abs(np.diff(z)))) or 1e-9
    window = int(np.clip(round(window_um / step), 3, max(3, len(z) // 4)))
    base = int(min(max(5 * window, 15), len(z))) | 1
    resid = y - median_filter(y, size=base, mode="nearest")
    return z, np.sqrt(uniform_filter1d(resid**2, window, mode="nearest"))


def locate_fringe(
    z_um: np.ndarray, signal: np.ndarray, window_um: float = 2.0, min_snr: float = 3.0
) -> FringeFind:
    """Position of maximum modulation: centroid of the profile around its peak (the contiguous
    part above half maximum). ``found`` needs ``peak / median >= min_snr``."""
    z, mod = modulation_profile(z_um, signal, window_um)
    peak_i = int(np.argmax(mod))
    peak = float(mod[peak_i])
    floor = float(np.median(mod))
    snr = peak / floor if floor > 0 else float("inf")
    above = mod >= 0.5 * peak
    lo = hi = peak_i
    while lo > 0 and above[lo - 1]:
        lo -= 1
    while hi < len(mod) - 1 and above[hi + 1]:
        hi += 1
    weights = mod[lo : hi + 1] ** 2
    position = float(np.sum(z[lo : hi + 1] * weights) / np.sum(weights))
    found = bool(snr >= min_snr)
    return FringeFind(found, position if found else float("nan"), peak, snr, z, mod)


@dataclass(frozen=True)
class FringeSearchResult:
    """Outcome of an automatic search (the stage ends at ``position_um`` if it was found)."""

    found: bool
    position_um: float  # maximum modulation (fine pass if available), NaN if not found
    start_um: float  # stage position when the search began
    range_um: float  # half range that was swept
    plan: FringeSearchPlan
    coarse: FringeFind | None = None
    fine: FringeFind | None = None
    aborted: bool = False
