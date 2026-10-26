"""Correlation + processing of a :class:`Measurement` (used after a scan and offline).

Everything here works on the raw timing data stored in the measurement, so the same code
re-runs a scan with another correlation or envelope method.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from oct_ui.core import correlation as corr
from oct_ui.core.models import (
    CorrelationMethod,
    EnvelopeMethod,
    Measurement,
    PositionAssignment,
    ProcessingSettings,
    ScanDirection,
    ScanMode,
)
from oct_ui.core.processing import (
    envelope_five_step,
    envelope_hilbert,
    envelope_lsq,
    remove_background,
    resample_uniform,
    to_log,
)

MIN_PROCESS_FRAMES = 16
VELOCITY_WINDOW_S = 0.03
STAGE_SPAN_MARGIN_NS = 20e6  # stage samples this far outside the frame time span are ignored
_MIN_LSQ_WINDOW_FRAMES = 5


def actual_exposure_ms(m: Measurement) -> float:
    """Exposure the camera really used (falls back to the requested one)."""
    cam = m.attrs.get("camera_settings") or {}
    return float(cam.get("exposure_ms", m.settings.exposure_ms))


def available_methods(m: Measurement) -> tuple[CorrelationMethod, ...]:
    """Correlation methods that the recorded data allow."""
    methods: list[CorrelationMethod] = []
    have_stage = len(m.stage_poll_position_um) >= 2
    if have_stage and m.n_frames >= 2:
        methods.append(CorrelationMethod.TIMESTAMP)
    if m.plan.trigger is not None and m.settings.method is CorrelationMethod.HW_TRIGGER:
        methods.append(CorrelationMethod.HW_TRIGGER)
    methods.append(CorrelationMethod.NOMINAL)
    return tuple(methods)


def interval_mask(m: Measurement, z_um: np.ndarray, margin_um: float = 0.0) -> np.ndarray:
    """Frames inside ``[start - margin, end + margin]`` (NaN positions are outside)."""
    s = m.settings
    with np.errstate(invalid="ignore"):
        return (z_um >= s.start_um - margin_um) & (z_um <= s.end_um + margin_um)


def _opt(arr: np.ndarray, missing_is_nan: bool) -> np.ndarray | None:
    """``None`` if no frame carries the value (all unknown)."""
    if missing_is_nan:
        return arr if np.isfinite(arr).any() else None
    return arr if (arr >= 0).any() else None


def _crossing_time_ns(
    t_ns: np.ndarray, pos_um: np.ndarray, level_um: float, forward: bool
) -> float:
    """First time the polled position reaches ``level_um`` moving in the scan direction."""
    order = np.argsort(t_ns, kind="stable")
    t, p = t_ns[order], pos_um[order]
    reached = p >= level_um if forward else p <= level_um
    # the stage first has to be on the near side (positioning move ended before the scan)
    before = ~reached
    if not before.any() or not reached.any():
        return float("nan")
    first_before = int(np.argmax(before))
    after = np.flatnonzero(reached[first_before:])
    if after.size == 0:
        return float("nan")
    j = first_before + int(after[0])
    if j == 0:
        return float(t[0])
    p0, p1 = p[j - 1], p[j]
    frac = 0.0 if p1 == p0 else (level_um - p0) / (p1 - p0)
    return float(t[j - 1] + np.clip(frac, 0.0, 1.0) * (t[j] - t[j - 1]))


def correlate(
    m: Measurement, method: CorrelationMethod, sync_offset_ns: float = 0.0
) -> PositionAssignment:
    """Assign a stage position to every frame with the requested method.

    NOMINAL reproduces the original EDU-OCT assumption ``z_i = start + i v / fps`` where
    ``i`` counts from the first frame received after the polled stage position reached the
    scan start (the original software triggers the camera at that moment).
    """
    plan, s = m.plan, m.settings
    n = m.n_frames
    stage_t, stage_pos = m.stage_poll_time_ns, m.stage_poll_position_um
    if n and len(stage_t):
        # rest periods before the camera started and after it stopped would only distort the
        # velocity statistics of the trajectory model
        near = (stage_t >= m.host_time_ns.min() - STAGE_SPAN_MARGIN_NS) & (
            stage_t <= m.host_time_ns.max() + STAGE_SPAN_MARGIN_NS
        )
        trim_t, trim_pos = stage_t[near], stage_pos[near]
    else:
        trim_t, trim_pos = stage_t, stage_pos
    frame_count = _opt(m.frame_count, missing_is_nan=False)
    cam_ts = _opt(m.cam_timestamp_ns, missing_is_nan=True)
    host = m.host_time_ns

    if method is CorrelationMethod.TIMESTAMP:
        if len(trim_pos) < 2:
            raise ValueError("timestamp correlation needs polled stage positions")
        return corr.assign_timestamp(
            frame_count,
            cam_ts,
            host,
            trim_t,
            trim_pos,
            actual_exposure_ms(m),
            sync_offset_ns=sync_offset_ns,
        )
    if method is CorrelationMethod.HW_TRIGGER:
        if plan.trigger is None:
            raise ValueError("this measurement was not recorded with hardware trigger")
        have_stage = len(trim_pos) >= 2
        return corr.assign_hw_trigger(
            n,
            plan.trigger,
            frame_count=frame_count,
            cam_timestamp_ns=cam_ts,
            host_time_ns=host,
            stage_t_ns=trim_t if have_stage else None,
            stage_pos_um=trim_pos if have_stage else None,
            exposure_ms=actual_exposure_ms(m),
            velocity_um_s=plan.velocity_um_s,
        )
    forward = s.direction is ScanDirection.FORWARD
    start_um = s.start_um if forward else s.end_um
    sign = 1.0 if forward else -1.0
    step_um = plan.velocity_um_s / plan.frame_rate_fps
    t_cross = (
        _crossing_time_ns(stage_t, stage_pos, start_um, forward)
        if len(stage_pos) >= 2
        else float("nan")
    )
    if np.isfinite(t_cross):
        i0 = int(np.searchsorted(host, t_cross, side="left"))
    else:  # no stage data: assume the camera started with the pre-run
        i0 = int(round(max(s.prerun_um, 0.0) / step_um))
    return corr.assign_nominal(
        n,
        start_um - sign * i0 * step_um,
        plan.velocity_um_s,
        plan.frame_rate_fps,
        s.direction,
    )


def _interp_rows(grid: np.ndarray, values: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Linear interpolation of ``values`` (len(grid), ...) from ``grid`` to ``z``."""
    hi = np.clip(np.searchsorted(grid, z, side="right"), 1, len(grid) - 1)
    lo = hi - 1
    dz = grid[hi] - grid[lo]
    w = np.clip(np.divide(z - grid[lo], dz, out=np.zeros_like(z), where=dz > 0), 0.0, 1.0)
    w = w.reshape((-1,) + (1,) * (values.ndim - 1))
    return values[lo] + (values[hi] - values[lo]) * w


def process_signal(
    z_um: np.ndarray,
    mask: np.ndarray,
    signal: np.ndarray,
    center_wavelength_nm: float,
    proc: ProcessingSettings,
) -> tuple[np.ndarray, np.ndarray]:
    """Background removal and envelope for the frames selected by ``mask``.

    Frames are processed in order of ascending ``z``; both outputs have the shape of
    ``signal`` and are NaN for frames that are not in ``mask``.
    """
    sig = np.asarray(signal, dtype=np.float64)
    out_signal = np.full(sig.shape, np.nan)
    out_env = np.full(sig.shape, np.nan)
    idx = np.flatnonzero(mask & np.isfinite(z_um))
    if len(idx) < MIN_PROCESS_FRAMES:
        return out_signal, out_env
    order = idx[np.argsort(z_um[idx], kind="stable")]
    z, y = z_um[order], sig[order]
    bg_free = remove_background(y, z, proc.background_window_um)
    step = float(np.median(np.abs(np.diff(z))))
    if step <= 0:
        return out_signal, out_env
    if proc.envelope_method is EnvelopeMethod.LSQ:
        window = int(np.clip(round(proc.lsq_window_um / step), _MIN_LSQ_WINDOW_FRAMES, len(z)))
        env = envelope_lsq(z, bg_free, center_wavelength_nm, window_frames=window)
    elif proc.envelope_method is EnvelopeMethod.HILBERT:
        grid, uniform = resample_uniform(z, bg_free, step)
        env = _interp_rows(grid, envelope_hilbert(uniform, step, center_wavelength_nm), z)
    else:
        env = envelope_five_step(bg_free)
    out_signal[order] = bg_free
    out_env[order] = env
    return out_signal, out_env


def velocity_statistics(
    z_um: np.ndarray, t_ns: np.ndarray, mask: np.ndarray, window_s: float = VELOCITY_WINDOW_S
) -> tuple[float, float] | None:
    """Mean speed (um/s) and relative ripple of the stage along the selected frames.

    Speeds are finite differences of the assigned positions over ``window_s`` (which
    averages out encoder quantisation), restricted to ``mask`` so that rest periods and
    the acceleration phase outside the scan range do not count. ``None`` if too few frames.
    """
    idx = np.flatnonzero(mask & np.isfinite(z_um) & np.isfinite(t_ns))
    if len(idx) < MIN_PROCESS_FRAMES:
        return None
    order = idx[np.argsort(t_ns[idx], kind="stable")]
    t, z = (t_ns[order] - t_ns[order[0]]) * 1e-9, z_um[order]
    dt = float(np.median(np.diff(t)))
    lag = max(2, int(round(window_s / dt))) if dt > 0 else 2
    if len(t) <= lag + 4:
        return None
    speed = np.abs((z[lag:] - z[:-lag]) / (t[lag:] - t[:-lag]))
    mean = float(np.mean(speed))
    return (mean, float(np.std(speed) / mean)) if mean > 0 else None


def evaluate(
    m: Measurement,
    method: CorrelationMethod | None = None,
    processing: ProcessingSettings | None = None,
    sync_offset_ns: float = 0.0,
    length_scale: float = 1.0,
) -> Measurement:
    """Return ``m`` with position assignment, quality and processed data (re)computed.

    ``length_scale`` (calibration, CONCEPT 4.4) is applied to the assigned positions here:
    the interval masks use the commanded (unscaled) stage coordinates, the returned ``z_um``
    is ``start + scale * (z - start)`` with ``start = settings.start_um``.
    """
    method = method if method is not None else m.settings.method
    proc = processing if processing is not None else m.processing
    assignment = correlate(m, method, sync_offset_ns)
    z_stage = assignment.z_um
    placed = assignment.valid & np.isfinite(z_stage)
    valid = placed & interval_mask(m, z_stage, margin_um=0.5 * m.plan.effective_step_nm * 1e-3)
    process_mask = placed & interval_mask(m, z_stage, margin_um=proc.context_um)
    z = corr.apply_length_scale(z_stage, length_scale, m.settings.start_um)
    signal_bg, envelope = process_signal(
        z, process_mask, m.primary_signal, m.settings.center_wavelength_nm, proc
    )
    quality = assignment.quality
    if method is not CorrelationMethod.NOMINAL:
        # the trajectory model also sees rest periods and ramps: judge the constant-velocity
        # part, i.e. the frames inside the scan range, from the assigned positions
        t_ns = m.cam_timestamp_ns if np.isfinite(m.cam_timestamp_ns).all() else m.host_time_ns
        stats = velocity_statistics(z, np.asarray(t_ns, dtype=np.float64), valid)
        if stats is not None:
            quality = dataclasses.replace(
                quality, velocity_mean_um_s=stats[0], velocity_ripple_rel=stats[1]
            )
    attrs = dict(m.attrs)
    attrs["correlation_extras"] = dict(assignment.extras)
    attrs["sync_offset_ns"] = float(sync_offset_ns)
    attrs["length_scale"] = float(length_scale)
    return dataclasses.replace(
        m,
        z_um=z,
        valid=valid,
        placed=placed,
        quality=quality,
        method_used=method,
        processing=proc,
        processed={"signal": signal_bg, "envelope": envelope},
        attrs=attrs,
    )


def sorted_valid(m: Measurement, key: str = "envelope") -> tuple[np.ndarray, np.ndarray]:
    """``(z, values)`` of the valid, processed frames sorted by ascending z."""
    if m.z_um is None or m.valid is None or key not in m.processed:
        raise ValueError("measurement has no processed data")
    values = m.processed[key]
    sel = np.flatnonzero(m.valid & np.isfinite(m.z_um))
    sel = sel[np.isfinite(values[sel]).reshape(len(sel), -1).all(axis=1)]
    order = sel[np.argsort(m.z_um[sel], kind="stable")]
    return m.z_um[order], values[order]


def bscan_image(m: Measurement, log: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Envelope image on a uniform z grid.

    Returns ``(z_um, image)`` with ``image`` of shape ``(n_z, n_x)``: linear amplitude
    (gray values) or, with ``log``, dB relative to 1 gray value.
    """
    if m.settings.mode is not ScanMode.B_SCAN:
        raise ValueError("B-scan image needs a B-scan measurement")
    z, env = sorted_valid(m, "envelope")
    step = float(np.median(np.abs(np.diff(z))))
    grid, image = resample_uniform(z, env, step)
    return grid, to_log(image) if log else image
