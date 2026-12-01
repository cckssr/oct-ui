"""Interferogram pre-processing and envelope detection (CONCEPT 6).

Arrays are ``(N, ...)`` with the stage-position (frame) axis first, so one function
handles a single A-scan ``(N,)`` and a B-scan ``(N, X)`` alike.
"""

from __future__ import annotations

import numpy as np
from scipy import fft as sp_fft
from scipy.ndimage import uniform_filter1d
from scipy.signal import savgol_filter

from oct_ui.core.models import StripOrientation

_LSQ_CHUNK_COLUMNS = 256


def mosaic_to_mono(mosaic: np.ndarray) -> np.ndarray:
    """Turn a raw Bayer mosaic into a mono image of the same shape and dtype.

    A colour sensor (e.g. CS135CU) delivers one filtered sample per pixel; in the near
    infrared the three filters transmit differently, so the raw frame shows a fine
    checkerboard. A sliding 2x2 mean always covers exactly one R, one B and two G cells,
    whatever the filter phase (ROI offset, flips), so no phase is needed. The last row
    and column are replicated to keep the shape.
    """
    wide = np.pad(mosaic, ((0, 1), (0, 1)), mode="edge").astype(np.uint32)
    total = wide[:-1, :-1] + wide[1:, :-1] + wide[:-1, 1:] + wide[1:, 1:]
    return ((total + 2) // 4).astype(mosaic.dtype)


def remove_background(
    signal: np.ndarray,
    z_um: np.ndarray,
    window_um: float,
    polyorder: int | None = None,
) -> np.ndarray:
    """Subtract a slowly varying background along axis 0.

    The window (``window_um`` of stage travel, converted with the median step) should
    cover several fringe periods (lambda/2 each). Moving average by default;
    ``polyorder`` selects a Savitzky-Golay filter of that order instead.
    """
    sig = np.asarray(signal, dtype=np.float64)
    step = float(np.median(np.abs(np.diff(np.asarray(z_um, dtype=np.float64)))))
    window = max(3, round(window_um / step)) if step > 0 else 3
    window = min(window, sig.shape[0])
    if polyorder is None:
        background = uniform_filter1d(sig, window, axis=0, mode="nearest")
    else:
        window += 1 - window % 2  # savgol needs an odd window
        window = min(window, sig.shape[0] - (1 - sig.shape[0] % 2))
        background = savgol_filter(sig, window, min(polyorder, window - 1), axis=0, mode="nearest")
    return sig - background


def resample_uniform(
    z_um: np.ndarray, values: np.ndarray, step_um: float
) -> tuple[np.ndarray, np.ndarray]:
    """Linear interpolation onto a uniform grid ``z_min + i * step_um`` along axis 0.

    Rows with non-finite z or values are dropped and the rest sorted by z.
    """
    z = np.asarray(z_um, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(z) & np.isfinite(v.reshape(len(z), -1)).all(axis=1)
    order = np.argsort(z[ok], kind="stable")
    z, v = z[ok][order], v[ok][order]
    if len(z) < 2:
        raise ValueError("need at least two valid samples to resample")
    n_out = int(np.floor((z[-1] - z[0]) / step_um + 1e-9)) + 1
    grid = z[0] + np.arange(n_out) * step_um
    hi = np.clip(np.searchsorted(z, grid, side="right"), 1, len(z) - 1)
    lo = hi - 1
    dz = z[hi] - z[lo]
    w = np.clip(np.divide(grid - z[lo], dz, out=np.zeros_like(grid), where=dz > 0), 0.0, 1.0)
    w = w.reshape((-1,) + (1,) * (v.ndim - 1))
    return grid, v[lo] + (v[hi] - v[lo]) * w


def envelope_hilbert(
    signal: np.ndarray,
    z_step_um: float,
    center_wavelength_nm: float,
    bandwidth_rel: float = 0.5,
) -> np.ndarray:
    """Fringe amplitude of a uniformly sampled interferogram via the analytic signal.

    The positive-frequency spectrum is band-passed with a Hann taper around the carrier
    ``fc = 2 / lambda0`` (cycles per stage-um) with edges ``fc * (1 +/- bandwidth_rel)``,
    then ``|analytic signal|`` is returned (equals ``b`` for ``b cos(...)``).
    """
    sig = np.asarray(signal, dtype=np.float64)
    n = sig.shape[0]
    nfft = sp_fft.next_fast_len(2 * n)
    freqs = sp_fft.fftfreq(nfft, d=z_step_um)
    fc = 2.0 / (center_wavelength_nm * 1e-3)
    u = (freqs - fc) / (bandwidth_rel * fc)
    gain = np.where(np.abs(u) < 1.0, 1.0 + np.cos(np.pi * u), 0.0)
    gain = gain.reshape((-1,) + (1,) * (sig.ndim - 1))
    spectrum = sp_fft.fft(sig - sig.mean(axis=0), nfft, axis=0)
    return np.abs(sp_fft.ifft(spectrum * gain, axis=0)[:n])


def _window_starts(n: int, window: int) -> np.ndarray:
    return np.clip(np.arange(n) - window // 2, 0, n - window)


def _lsq_chunk(
    y: np.ndarray, gram: np.ndarray, basis: np.ndarray, starts: np.ndarray, window: int
) -> np.ndarray:
    """Amplitude for the columns of ``y`` (N, P) given per-window Gram matrices."""

    def window_sum(a: np.ndarray) -> np.ndarray:
        cs = np.concatenate([np.zeros((1,) + a.shape[1:]), np.cumsum(a, axis=0)])
        return cs[starts + window] - cs[starts]

    rhs = np.stack([window_sum(y * basis[:, i : i + 1]) for i in range(3)], axis=1)
    coef = np.linalg.solve(gram, rhs)  # (N, 3, P)
    return np.hypot(coef[:, 1], coef[:, 2])


def envelope_lsq(
    z_um: np.ndarray,
    signal: np.ndarray,
    center_wavelength_nm: float,
    window_frames: int = 8,
) -> np.ndarray:
    """Position-aware sliding-window least-squares fringe amplitude.

    In each window of ``window_frames`` frames, fit ``a + b cos(4 pi z / lambda0) +
    c sin(4 pi z / lambda0)`` with the *measured* ``z`` and return ``sqrt(b^2 + c^2)``
    (equals ``b`` for ``b cos(...)``). Valid for any step size and non-uniform
    spacing; the window should span at least about one fringe period (lambda0 / 2).
    Windows are shifted, not shrunk, at the ends of the scan.
    """
    z = np.asarray(z_um, dtype=np.float64)
    sig = np.asarray(signal, dtype=np.float64)
    n = len(z)
    window = int(min(max(window_frames, 3), n))
    phase = 4.0 * np.pi * (z - z.mean()) / (center_wavelength_nm * 1e-3)
    basis = np.stack([np.ones(n), np.cos(phase), np.sin(phase)], axis=1)
    starts = _window_starts(n, window)
    outer = (basis[:, :, None] * basis[:, None, :]).reshape(n, 9)
    cs = np.concatenate([np.zeros((1, 9)), np.cumsum(outer, axis=0)])
    gram = (cs[starts + window] - cs[starts]).reshape(n, 3, 3)
    gram = gram + 1e-8 * window * np.eye(3)

    flat = (sig - sig.mean(axis=0)).reshape(n, -1)
    out = np.empty(flat.shape)
    for c0 in range(0, flat.shape[1], _LSQ_CHUNK_COLUMNS):
        out[:, c0 : c0 + _LSQ_CHUNK_COLUMNS] = _lsq_chunk(
            flat[:, c0 : c0 + _LSQ_CHUNK_COLUMNS], gram, basis, starts, window
        )
    return out.reshape(sig.shape)


def envelope_five_step(frames: np.ndarray, scale: float = 0.5) -> np.ndarray:
    """EDU-OCT five-step envelope (manual Eq. 37) over consecutive frames.

    For frames ``I1..I5`` with a phase step of pi/2 (lambda0/8 stage travel)::

        I_5step = sqrt((I2 - I4)^2 - (I1 - I3)(I3 - I5))

    This is the Hariharan/Larkin five-step amplitude in product form. For
    ``I_k = a + b cos(phi + (k - 3) d)`` it equals ``2 b sin(d)^2``, i.e. ``2 b`` at
    ``d = 90 deg`` and independent of ``phi``; other steps give a constant amplitude
    bias (and a fluctuating one if the step varies). ``scale=0.5`` returns ``b`` like
    the other envelope functions; pass 1 for the raw manual formula.

    Input ``(N, ...)``; output has the same shape, centred on each 5-frame window, with
    NaN for the first and last two frames.
    """
    f = np.asarray(frames, dtype=np.float64)
    n = f.shape[0]
    if n < 5:
        raise ValueError("five-step envelope needs at least 5 frames")
    i1, i2, i3, i4, i5 = (f[k : n - 4 + k] for k in range(5))
    amp = np.sqrt(np.maximum((i2 - i4) ** 2 - (i1 - i3) * (i3 - i5), 0.0))
    out = np.full(f.shape, np.nan)
    out[2 : n - 2] = scale * amp
    return out


def to_log(x: np.ndarray, floor: float = 1e-6) -> np.ndarray:
    """Amplitude in dB: ``20 log10(max(x, floor))``."""
    return 20.0 * np.log10(np.maximum(np.asarray(x, dtype=np.float64), floor))


def to_display_8bit(x: np.ndarray, vmin: float, vmax: float, log: bool = False) -> np.ndarray:
    """Scale to uint8; ``vmin``/``vmax`` are in the displayed domain (dB if ``log``)."""
    v = to_log(x) if log else np.asarray(x, dtype=np.float64)
    if vmax <= vmin:
        return np.zeros(v.shape, dtype=np.uint8)
    return np.rint(np.clip((v - vmin) / (vmax - vmin), 0.0, 1.0) * 255.0).astype(np.uint8)


def reduce_a_scan(
    frames: np.ndarray, pixel_in_roi: tuple[int, int], region: int | None = 1
) -> np.ndarray:
    """One value per frame: mean over a ``region`` x ``region`` box around the pixel.

    ``frames`` is ``(N, H, W)``, ``pixel_in_roi`` is ``(x, y)`` in ROI coordinates,
    ``region=None`` averages the whole ROI. The box is clipped at the ROI border.
    """
    f = np.asarray(frames)
    if region is None:
        return f.mean(axis=(1, 2), dtype=np.float64)
    x, y = pixel_in_roi
    lo = region // 2
    sub = f[:, max(0, y - lo) : y - lo + region, max(0, x - lo) : x - lo + region]
    return sub.mean(axis=(1, 2), dtype=np.float64)


def reduce_b_scan(frames: np.ndarray, orientation: StripOrientation) -> np.ndarray:
    """Average across the strip's short axis: ``(N, H, W)`` -> ``(N, W)`` or ``(N, H)``."""
    axis = 1 if orientation is StripOrientation.HORIZONTAL else 2
    return np.asarray(frames).mean(axis=axis, dtype=np.float64)
