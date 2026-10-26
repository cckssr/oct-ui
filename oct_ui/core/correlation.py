"""Camera frame <-> stage position assignment (CONCEPT 4).

All functions take plain arrays. Times are nanoseconds on the host clock
(``time.perf_counter_ns``) unless named ``cam_*``; positions are stage micrometres.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import make_smoothing_spline
from scipy.ndimage import uniform_filter1d

from oct_ui.core.models import (
    CorrelationMethod,
    FrameQuality,
    PositionAssignment,
    ScanDirection,
    TriggerSettings,
)

_NS_PER_S = 1e9
_MIN_FIT_SAMPLES = 5
_VELOCITY_SMOOTH_S = 0.1  # smoothing of the velocity estimate for the ripple metric
_CONSTANT_VELOCITY_REL = 0.3  # |v - median| < 30 % counts as the constant-velocity part
_GAP_THRESHOLD = 1.5  # inter-frame time > 1.5 periods means missed frames
MAX_CLOCK_DRIFT_PPM = 1000.0  # plausible bound for a camera crystal vs the host clock


@dataclass(frozen=True)
class ClockMapping:
    """Linear map camera clock -> host clock: ``host_ns = slope * cam_ns + offset_ns``."""

    slope: float
    offset_ns: float
    drift_ppm: float

    def __call__(self, cam_ns: np.ndarray | float) -> np.ndarray:
        return self.slope * np.asarray(cam_ns, dtype=np.float64) + self.offset_ns


@dataclass(frozen=True)
class Trajectory:
    """Stage position model ``z(t)``; evaluation outside the sampled time span gives NaN."""

    t0_ns: float
    t_min_ns: float
    t_max_ns: float
    position_fn: Callable[[np.ndarray], np.ndarray]  # takes seconds since t0_ns
    velocity_fn: Callable[[np.ndarray], np.ndarray]  # um/s, takes seconds since t0_ns
    residual_rms_nm: float
    velocity_mean_um_s: float
    velocity_ripple_rel: float

    def contains(self, t_ns: np.ndarray | float) -> np.ndarray:
        t = np.asarray(t_ns, dtype=np.float64)
        return (t >= self.t_min_ns) & (t <= self.t_max_ns)

    def _seconds(self, t_ns: np.ndarray | float) -> np.ndarray:
        return (np.asarray(t_ns, dtype=np.float64) - self.t0_ns) / _NS_PER_S

    def __call__(self, t_ns: np.ndarray | float) -> np.ndarray:
        z = np.asarray(self.position_fn(self._seconds(t_ns)), dtype=np.float64)
        return np.where(self.contains(t_ns), z, np.nan)

    def velocity_um_s(self, t_ns: np.ndarray | float) -> np.ndarray:
        v = np.asarray(self.velocity_fn(self._seconds(t_ns)), dtype=np.float64)
        return np.where(self.contains(t_ns), v, np.nan)


def fit_clock_mapping(
    cam_ns: np.ndarray,
    host_ns: np.ndarray,
    n_blocks: int | None = None,
    max_drift_ppm: float = MAX_CLOCK_DRIFT_PPM,
) -> ClockMapping:
    """Lower-envelope fit of host time vs camera time.

    USB latency is never negative, so the fit follows the per-block minima of
    ``host - fit`` (block count ``n_blocks``, default ``min(30, N // 8)``). This is
    insensitive to the latency distribution and also yields the clock drift. The
    constant minimum latency stays in the offset (absorbed by the sync offset).

    A start-up transient (the host lags behind for the first frames, then catches up)
    looks like a clock drift on short scans; crystal clocks drift by far less than
    ``max_drift_ppm``, so a larger fitted slope is discarded (slope 1, drift 0) and only
    the offset is taken from the lower envelope.
    """
    cam = np.asarray(cam_ns, dtype=np.float64)
    host = np.asarray(host_ns, dtype=np.float64)
    ok = np.isfinite(cam) & np.isfinite(host)
    if ok.sum() < 2:
        raise ValueError("need at least two finite timestamp pairs")
    order = np.argsort(cam[ok], kind="stable")
    c0, h0 = cam[ok][order][0], host[ok][order][0]
    x, y = cam[ok][order] - c0, host[ok][order] - h0
    slope, icpt = np.polyfit(x, y, 1)
    blocks = n_blocks if n_blocks is not None else min(30, len(x) // 8)
    if blocks >= 2:
        groups = np.array_split(np.arange(len(x)), blocks)
        for _ in range(3):
            resid = y - (slope * x + icpt)
            picks = np.array([g[np.argmin(resid[g])] for g in groups])
            slope, icpt = np.polyfit(x[picks], y[picks], 1)
    else:
        icpt += float(np.min(y - (slope * x + icpt)))
    if abs(slope - 1.0) > max_drift_ppm * 1e-6:
        slope = 1.0
        icpt = float(np.min(y - slope * x))
    return ClockMapping(
        slope=float(slope),
        offset_ns=float(h0 - slope * c0 + icpt),
        drift_ppm=float((slope - 1.0) * 1e6),
    )


def _velocity_stats(
    velocity_fn: Callable[[np.ndarray], np.ndarray], t_s: np.ndarray
) -> tuple[float, float]:
    """Mean velocity and relative ripple on the constant-velocity part."""
    span = float(t_s[-1] - t_s[0])
    n = max(len(t_s), 50)
    grid = np.linspace(t_s[0], t_s[-1], n)
    v = np.asarray(velocity_fn(grid), dtype=np.float64)
    window = max(1, round(_VELOCITY_SMOOTH_S / (span / (n - 1)))) if span > 0 else 1
    v = uniform_filter1d(v, window, mode="nearest")
    median = float(np.median(v))
    steady = v[np.abs(v - median) <= _CONSTANT_VELOCITY_REL * abs(median)]
    if steady.size == 0 or abs(median) < 1e-12:
        return median, 0.0
    mean = float(np.mean(steady))
    return mean, float(np.std(steady) / abs(mean))


def _noise_sigma_um(ts: np.ndarray, pos: np.ndarray) -> float:
    """Robust white-noise level from deviations of each sample from its neighbours' chord."""
    w = (ts[1:-1] - ts[:-2]) / (ts[2:] - ts[:-2])
    err = pos[1:-1] - (pos[:-2] + w * (pos[2:] - pos[:-2]))
    err = err / np.sqrt(1.0 + w**2 + (1.0 - w) ** 2)
    return float(np.median(np.abs(err - np.median(err))) / 0.6745)


def _discrepancy_spline(ts: np.ndarray, pos: np.ndarray):
    """Smoothing spline whose residual RMS matches the estimated sample noise.

    GCV over-smooths staircase (encoder-quantised) data and removes the velocity
    ripple, so the smoothing parameter is chosen by the discrepancy principle instead.
    """
    sigma = _noise_sigma_um(ts, pos)
    lo, hi = -14.0, 6.0  # log10 of the smoothing parameter
    best = make_smoothing_spline(ts, pos, lam=10.0**lo)
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        spline = make_smoothing_spline(ts, pos, lam=10.0**mid)
        if np.sqrt(np.mean((pos - spline(ts)) ** 2)) > sigma:
            hi = mid
        else:
            lo, best = mid, spline
    return best


def fit_trajectory(
    stage_t_ns: np.ndarray,
    stage_pos_um: np.ndarray,
    lam: float | None = None,
    method: str = "spline",
) -> Trajectory:
    """Fit ``z(t)`` through polled stage positions.

    ``method="spline"`` uses a cubic smoothing spline (``lam`` = smoothing parameter,
    default: residual RMS matched to the sample noise estimated from second
    differences, which keeps real velocity ripple); ``"linear"`` or fewer than five
    samples gives piecewise-linear interpolation. The velocity ripple is computed
    from the 0.1 s-smoothed derivative and still contains some encoder-quantisation
    noise, so treat it as an upper bound.
    """
    t = np.asarray(stage_t_ns, dtype=np.float64)
    pos = np.asarray(stage_pos_um, dtype=np.float64)
    ok = np.isfinite(t) & np.isfinite(pos)
    order = np.argsort(t[ok], kind="stable")
    t, pos = t[ok][order], pos[ok][order]
    keep = np.concatenate([[True], np.diff(t) > 0])
    t, pos = t[keep], pos[keep]
    if len(t) < 2:
        raise ValueError("need at least two stage samples")
    t0 = float(t[0])
    ts = (t - t0) / _NS_PER_S

    if method == "spline" and len(ts) >= _MIN_FIT_SAMPLES:
        spline = (
            _discrepancy_spline(ts, pos) if lam is None else make_smoothing_spline(ts, pos, lam=lam)
        )
        position_fn: Callable[[np.ndarray], np.ndarray] = spline
        velocity_fn: Callable[[np.ndarray], np.ndarray] = spline.derivative()
    else:
        slopes = np.diff(pos) / np.diff(ts)

        def position_fn(s: np.ndarray) -> np.ndarray:
            return np.interp(s, ts, pos)

        def velocity_fn(s: np.ndarray) -> np.ndarray:
            idx = np.clip(np.searchsorted(ts, s, side="right") - 1, 0, len(slopes) - 1)
            return slopes[idx]

    residual_nm = float(np.sqrt(np.mean((pos - position_fn(ts)) ** 2)) * 1e3)
    v_mean, ripple = _velocity_stats(velocity_fn, ts)
    return Trajectory(
        t0_ns=t0,
        t_min_ns=float(t[0]),
        t_max_ns=float(t[-1]),
        position_fn=position_fn,
        velocity_fn=velocity_fn,
        residual_rms_nm=residual_nm,
        velocity_mean_um_s=v_mean,
        velocity_ripple_rel=ripple,
    )


def detect_missed_frames(
    frame_count: np.ndarray | None = None,
    times_ns: np.ndarray | None = None,
    expected_period_ns: float | None = None,
) -> np.ndarray:
    """Number of frames missed immediately before each frame, shape (N,).

    Uses gaps in the camera counter and/or inter-frame times (a gap of ``k`` periods
    means ``k - 1`` missed frames); where both are available the larger value wins.
    ``expected_period_ns`` defaults to the median inter-frame time.
    """
    if frame_count is None and times_ns is None:
        raise ValueError("need frame_count or times_ns")
    n = len(frame_count) if frame_count is not None else len(times_ns)  # type: ignore[arg-type]
    gaps = np.zeros(n, dtype=np.int64)
    if times_ns is not None and n > 1:
        dt = np.diff(np.asarray(times_ns, dtype=np.float64))
        finite = dt[np.isfinite(dt)]
        period = (
            expected_period_ns
            if expected_period_ns
            else (float(np.median(finite)) if finite.size else 0.0)
        )
        if period > 0:
            with np.errstate(invalid="ignore"):
                k = np.rint(dt / period) - 1
                k = np.where(np.isfinite(k) & (dt >= _GAP_THRESHOLD * period), k, 0)
            gaps[1:] = np.maximum(k, 0).astype(np.int64)
    if frame_count is not None and n > 1:
        dc = np.diff(np.asarray(frame_count, dtype=np.float64)) - 1
        dc = np.where(np.isfinite(dc), np.maximum(dc, 0), 0)
        gaps[1:] = np.maximum(gaps[1:], dc.astype(np.int64))
    return gaps


def _frame_times_ns(
    cam_timestamp_ns: np.ndarray | None,
    host_time_ns: np.ndarray,
    exposure_ms: float,
    sync_offset_ns: float,
) -> tuple[np.ndarray, ClockMapping | None]:
    """Exposure-centre time of every frame on the host clock."""
    host = np.asarray(host_time_ns, dtype=np.float64)
    if cam_timestamp_ns is not None:
        cam = np.asarray(cam_timestamp_ns, dtype=np.float64)
        if np.isfinite(cam).sum() >= 2:
            mapping = fit_clock_mapping(cam, host)
            return mapping(cam) + 0.5 * exposure_ms * 1e6 + sync_offset_ns, mapping
    return host + sync_offset_ns, None


def _quality(
    n_frames: int,
    n_missed: int,
    trajectory: Trajectory | None,
    drift_ppm: float,
    notes: list[str],
) -> FrameQuality:
    return FrameQuality(
        n_frames=n_frames,
        n_missed=n_missed,
        velocity_mean_um_s=trajectory.velocity_mean_um_s if trajectory else 0.0,
        velocity_ripple_rel=trajectory.velocity_ripple_rel if trajectory else 0.0,
        position_residual_rms_nm=trajectory.residual_rms_nm if trajectory else 0.0,
        clock_drift_ppm=drift_ppm,
        notes=tuple(notes),
    )


def assign_timestamp(
    frame_count: np.ndarray | None,
    cam_timestamp_ns: np.ndarray | None,
    host_time_ns: np.ndarray,
    stage_t_ns: np.ndarray,
    stage_pos_um: np.ndarray,
    exposure_ms: float,
    sync_offset_ns: float = 0.0,
    expected_period_ns: float | None = None,
) -> PositionAssignment:
    """Method A: ``z_i = z(t_i)`` with ``t_i`` = mapped camera time + exposure/2 + sync offset.

    Without usable camera timestamps the host receive time is used directly (noisier).
    Frames outside the sampled stage time span are marked invalid.
    """
    t_frame, mapping = _frame_times_ns(cam_timestamp_ns, host_time_ns, exposure_ms, sync_offset_ns)
    notes: list[str] = []
    if mapping is None:
        notes.append("host_time_fallback")
    trajectory = fit_trajectory(stage_t_ns, stage_pos_um)
    z = trajectory(t_frame)
    valid = np.isfinite(z)
    if not valid.all():
        notes.append(f"frames_outside_stage_span:{int((~valid).sum())}")
    gaps = detect_missed_frames(frame_count, t_frame, expected_period_ns)
    drift = mapping.drift_ppm if mapping is not None else 0.0
    return PositionAssignment(
        z_um=z,
        valid=valid,
        quality=_quality(len(z), int(gaps.sum()), trajectory, drift, notes),
        method=CorrelationMethod.TIMESTAMP,
        extras={"clock_drift_ppm": drift, "sync_offset_ns": float(sync_offset_ns)},
    )


def _pulse_indices(
    n_frames: int,
    frame_count: np.ndarray | None,
    cam_timestamp_ns: np.ndarray | None,
    host_time_ns: np.ndarray | None,
    expected_period_ns: float | None,
) -> np.ndarray:
    """Trigger-pulse index of every received frame (index shift after missed pulses)."""
    times = cam_timestamp_ns
    if times is None or np.isfinite(np.asarray(times, dtype=np.float64)).sum() < 2:
        times = host_time_ns
    if times is None and frame_count is None:
        return np.arange(n_frames, dtype=np.int64)
    gaps = detect_missed_frames(frame_count, times, expected_period_ns)
    return np.arange(n_frames) + np.cumsum(gaps)


def _pulse_speed_um_s(
    k: np.ndarray, cam_timestamp_ns: np.ndarray | None, step_um: float, fallback: float | None
) -> float | None:
    """Stage speed from the pulse index vs camera time (slope of a line fit), else ``fallback``."""
    if cam_timestamp_ns is not None and len(k) >= 2:
        t = np.asarray(cam_timestamp_ns, dtype=np.float64)
        ok = np.isfinite(t)
        if ok.sum() >= 2 and np.ptp(t[ok]) > 0:
            slope = np.polyfit(t[ok] * 1e-9, k[ok].astype(np.float64), 1)[0]
            if slope > 0:
                return float(slope * step_um)
    return None if fallback is None else abs(float(fallback))


def assign_hw_trigger(
    n_frames: int,
    trigger: TriggerSettings,
    frame_count: np.ndarray | None = None,
    cam_timestamp_ns: np.ndarray | None = None,
    host_time_ns: np.ndarray | None = None,
    expected_period_ns: float | None = None,
    stage_t_ns: np.ndarray | None = None,
    stage_pos_um: np.ndarray | None = None,
    exposure_ms: float = 0.0,
    velocity_um_s: float | None = None,
) -> PositionAssignment:
    """Method B: ``z_i = start +/- k_i * step + shift`` with pulse index ``k_i``.

    A trigger pulse marks the *start* of the exposure, so the frame's effective position
    is the exposure centre, ``shift = +/- v * exposure / 2`` along the scan direction
    (``extras["exposure_shift_nm"]``, signed). ``v`` is the pulse rate times the step from
    the camera timestamps (``velocity_um_s`` is the fallback), ``exposure_ms = 0`` disables
    the correction.

    ``n_frames`` is the number of received frames. Missed pulses (a gap of ``k``
    periods in the camera timestamps, or a counter gap) shift the indices of all later
    frames; pulses missing at the end count as missed too. Frames beyond
    ``trigger.num_pulses`` are invalid. With stage samples and host times the result
    is cross-checked against the polled trajectory (``extras["stage_check_rms_nm"]``,
    mean offset removed).
    """
    k = _pulse_indices(n_frames, frame_count, cam_timestamp_ns, host_time_ns, expected_period_ns)
    sign = 1.0 if trigger.forward else -1.0
    valid = (k >= 0) & (k < trigger.num_pulses)
    speed = _pulse_speed_um_s(k, cam_timestamp_ns, trigger.step_nm * 1e-3, velocity_um_s)
    shift_um = sign * speed * 0.5 * exposure_ms * 1e-3 if speed is not None else 0.0
    z = trigger.start_um + sign * k * trigger.step_nm * 1e-3 + shift_um
    z = np.where(valid, z, np.nan)

    n_missed = int(k[-1] + 1 - n_frames) if n_frames else 0
    trailing = max(0, trigger.num_pulses - (int(k[-1]) + 1)) if n_frames else trigger.num_pulses
    notes: list[str] = []
    if n_missed:
        notes.append(f"missed_triggers:{n_missed}")
    if trailing:
        notes.append(f"trailing_pulses_missing:{trailing}")
    extras: dict[str, float] = {"exposure_shift_nm": float(shift_um * 1e3)}

    trajectory = None
    drift = 0.0
    if stage_t_ns is not None and stage_pos_um is not None and host_time_ns is not None:
        t_frame, mapping = _frame_times_ns(cam_timestamp_ns, host_time_ns, exposure_ms, 0.0)
        trajectory = fit_trajectory(stage_t_ns, stage_pos_um)
        z_stage = trajectory(t_frame)
        both = valid & np.isfinite(z_stage)
        if both.any():
            diff = z_stage[both] - z[both]
            extras["stage_check_rms_nm"] = float(np.std(diff) * 1e3)
        drift = mapping.drift_ppm if mapping is not None else 0.0
    return PositionAssignment(
        z_um=z,
        valid=valid,
        quality=_quality(n_frames, n_missed + trailing, trajectory, drift, notes),
        method=CorrelationMethod.HW_TRIGGER,
        extras=extras,
    )


def assign_nominal(
    n_frames: int,
    start_um: float,
    velocity_um_s: float,
    fps: float,
    direction: ScanDirection = ScanDirection.FORWARD,
) -> PositionAssignment:
    """Method C: ``z_i = start +/- i * v / fps`` (original EDU-OCT behaviour)."""
    sign = 1.0 if direction is ScanDirection.FORWARD else -1.0
    z = start_um + sign * np.arange(n_frames) * abs(velocity_um_s) / fps
    quality = FrameQuality(
        n_frames=n_frames,
        n_missed=0,
        velocity_mean_um_s=abs(velocity_um_s),
        velocity_ripple_rel=0.0,
        position_residual_rms_nm=0.0,
        notes=("nominal",),
    )
    return PositionAssignment(
        z_um=z,
        valid=np.ones(n_frames, dtype=bool),
        quality=quality,
        method=CorrelationMethod.NOMINAL,
    )


def estimate_sync_offset(z_fwd_peak_um: float, z_bwd_peak_um: float, velocity_um_s: float) -> float:
    """Sync offset (ns) from the same feature measured forward and backward.

    A frame time that is early by ``d`` shifts the forward result by ``-v d`` and the
    backward result by ``+v d``; the returned value is the correction to pass as
    ``sync_offset_ns`` to :func:`assign_timestamp`.
    """
    return (z_bwd_peak_um - z_fwd_peak_um) / (2.0 * abs(velocity_um_s)) * _NS_PER_S


def apply_length_scale(z_um: np.ndarray, scale: float, ref_um: float) -> np.ndarray:
    """Length-scale calibration (CONCEPT 4.4): ``z' = ref + scale * (z - ref)``.

    ``scale`` is the true stage displacement per reported displacement. Only displacements
    relative to ``ref_um`` (the scan start) are scaled; the reference stays where the
    stage was commanded, so marks and scan ranges in stage coordinates remain valid.
    """
    if scale == 1.0:
        return np.asarray(z_um, dtype=np.float64)
    return ref_um + scale * (np.asarray(z_um, dtype=np.float64) - ref_um)
