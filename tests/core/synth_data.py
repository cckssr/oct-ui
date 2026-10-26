"""Synthetic acquisition data for core tests (simulated OCT signal and stage/camera timing)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from oct_ui.core.models import STAGE_NM_PER_COUNT, Roi
from oct_ui.core.simulation import SimulatedWorld, render_frame

HOST_T0_NS = 3.0e12
CAM_T0_NS = 7.0e11
BASE_LATENCY_NS = 0.2e6


def render_frames(
    world: SimulatedWorld,
    z_um: np.ndarray,
    roi: Roi,
    exposure_ms: float = 1.0,
    velocity_um_s: float = 14.4,
    seed: int = 0,
) -> np.ndarray:
    """Stack of simulated frames, shape (N, H, W)."""
    rng = np.random.default_rng(seed)
    return np.stack(
        [render_frame(world, float(z), roi, exposure_ms, velocity_um_s, rng) for z in z_um]
    )


def stage_trajectory(
    t_s: np.ndarray, z0_um: float, v_um_s: float, ripple: float, ripple_hz: float, sign: int = 1
) -> np.ndarray:
    """Position for a velocity ``v (1 + ripple sin(2 pi f t))``."""
    omega = 2.0 * np.pi * ripple_hz
    return z0_um + sign * v_um_s * (t_s + ripple * (1.0 - np.cos(omega * t_s)) / omega)


def quantise_counts(z_um: np.ndarray) -> np.ndarray:
    step = STAGE_NM_PER_COUNT * 1e-3
    return np.rint(z_um / step) * step


@dataclass
class TimestampScan:
    frame_count: np.ndarray
    cam_ns: np.ndarray
    host_ns: np.ndarray
    stage_t_ns: np.ndarray
    stage_pos_um: np.ndarray
    z_true_um: np.ndarray  # at the exposure centre
    exposure_ms: float
    sync_offset_ns: float  # calibration that removes the constant minimum latency
    n_dropped: int


def make_timestamp_scan(
    seed: int = 1,
    v_um_s: float = 15.0,
    duration_s: float = 6.0,
    fps: float = 165.0,
    exposure_ms: float = 1.0,
    ripple: float = 0.03,
    ripple_hz: float = 1.3,
    drift_ppm: float = 50.0,
    dropped: tuple[int, ...] = (100, 101, 400, 700),
    z0_um: float = 11_900.0,
    sign: int = 1,
) -> TimestampScan:
    rng = np.random.default_rng(seed)
    n = int(duration_s * fps)
    period_cam_ns = 1e9 / fps
    cam = CAM_T0_NS + np.arange(n) * period_cam_ns
    start_s = (cam - CAM_T0_NS) * (1.0 + drift_ppm * 1e-6) * 1e-9 + 0.5  # 0.5 s stage lead-in
    centre_s = start_s + 0.5 * exposure_ms * 1e-3
    z_true = stage_trajectory(centre_s, z0_um, v_um_s, ripple, ripple_hz, sign)

    latency_ns = BASE_LATENCY_NS + np.minimum(rng.exponential(0.4e6, n), 1.8e6)
    host = HOST_T0_NS + start_s * 1e9 + exposure_ms * 1e6 + latency_ns

    poll_s = np.cumsum(rng.uniform(0.017, 0.023, int((duration_s + 1.5) / 0.02)))
    sample_s = poll_s + rng.normal(0.0, 0.3e-3, poll_s.size)  # true sampling instant
    stage_pos = quantise_counts(stage_trajectory(sample_s, z0_um, v_um_s, ripple, ripple_hz, sign))

    keep = np.ones(n, dtype=bool)
    keep[list(dropped)] = False
    return TimestampScan(
        frame_count=np.arange(n, dtype=float)[keep],
        cam_ns=cam[keep],
        host_ns=host[keep],
        stage_t_ns=HOST_T0_NS + poll_s * 1e9,
        stage_pos_um=stage_pos,
        z_true_um=z_true[keep],
        exposure_ms=exposure_ms,
        sync_offset_ns=-(exposure_ms * 1e6 + BASE_LATENCY_NS),
        n_dropped=len(dropped),
    )


def rms_nm(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.sqrt(np.mean((a - b) ** 2)) * 1e3)
