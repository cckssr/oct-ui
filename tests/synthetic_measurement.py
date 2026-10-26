"""Synthetic processed measurements for storage/export tests (no devices involved)."""

from __future__ import annotations

import dataclasses

import numpy as np

from oct_ui.core import pipeline
from oct_ui.core.models import (
    CameraLimits,
    CorrelationMethod,
    Measurement,
    ScanMode,
    ScanSettings,
)
from oct_ui.core.scan_planning import plan_scan
from oct_ui.infrastructure.storage import (
    MeasurementWriter,
    initial_attrs,
    measurement_attrs,
)

FPS = 1000.0
STEP_UM = 0.0875
HOST0_NS = 5.0e12
N_X = 48


def make_measurement(
    mode: ScanMode = ScanMode.A_SCAN,
    method: CorrelationMethod = CorrelationMethod.TIMESTAMP,
    processed: bool = True,
    peaks_um: tuple[float, ...] = (12_000.0,),
    span_um: float = 16.0,
) -> Measurement:
    """Constant-velocity scan from 11 992 um with a fringe burst at every ``peaks_um``; the scan
    interval is the whole travel minus 4 um pre-/post-run."""
    s = ScanSettings(
        mode,
        method,
        11_996.0,
        11_988.0 + span_um,
        87.45,
        0.5,
        pixel=(640, 512),
        strip_center=512,
        strip_width=8,
        prerun_um=4.0,
    )
    plan = dataclasses.replace(
        plan_scan(s, CameraLimits()), velocity_um_s=STEP_UM * FPS, frame_rate_fps=FPS
    )
    n = int(span_um / STEP_UM) + 1
    t = np.arange(n) / FPS
    z = 11_992.0 + STEP_UM * FPS * t
    rng = np.random.default_rng(1)

    def fringe(peak_um: float) -> np.ndarray:
        env = np.exp(-4 * np.log(2) * ((z - peak_um) / 1.5) ** 2)
        return 200.0 + 60.0 * env * np.cos(4 * np.pi * (z - peak_um) / 0.6)

    sig = 200.0 + sum(fringe(p) - 200.0 for p in peaks_um) + rng.normal(0, 0.5, n)
    signals = {"pixel": sig, "region_mean": sig + 0.1}
    if mode is ScanMode.B_SCAN:
        lines = np.stack([fringe(11_999.0 + 0.05 * x) for x in range(N_X)], axis=1)
        signals = {"lines": lines + rng.normal(0, 0.5, lines.shape)}
    poll_t = np.arange(-0.02, t[-1] + 0.05, 0.01)
    poll_z = 11_992.0 + STEP_UM * FPS * np.clip(poll_t, 0.0, None)
    m = Measurement(
        settings=s,
        plan=plan,
        frame_count=np.arange(n, dtype=np.int64),
        cam_timestamp_ns=2.0e11 + t * 1e9,
        host_time_ns=(HOST0_NS + t * 1e9 + 0.3e6).astype(np.int64),
        signals=signals,
        stage_poll_request_ns=(HOST0_NS + poll_t * 1e9 - 1e5).astype(np.int64),
        stage_poll_reply_ns=(HOST0_NS + poll_t * 1e9 + 1e5).astype(np.int64),
        stage_poll_position_um=np.round(poll_z / 0.02915) * 0.02915,
        attrs={
            "app_version": "test",
            "created": "2026-10-26T10:00:00+01:00",
            "camera_settings": {"exposure_ms": 0.5},
            "roi": [0, 508, 1279, 515] if mode is ScanMode.B_SCAN else [624, 504, 655, 519],
        },
    )
    if processed:
        m = pipeline.evaluate(m, method=CorrelationMethod.TIMESTAMP, sync_offset_ns=-0.55e6)
    return m


def write_measurement_file(path, m, raw=None):
    """Write ``m`` (and optional raw frames) like the scan engine does; returns nothing."""
    attrs = initial_attrs(
        m.settings,
        m.plan,
        app_version="test",
        camera_info={"model": "Sim", "serial": "SIM1"},
        camera_settings={"exposure_ms": 0.5},
        devices={"stage": "KDC-SIM"},
        calibrations={"sync_offset_ns": 0},
        roi=list(m.attrs["roi"]),
    )
    tails = {k: v.shape[1:] for k, v in m.signals.items()}
    with MeasurementWriter(
        path, attrs, signal_tails=tails, raw_shape=None if raw is None else raw.shape[1:]
    ) as w:
        half = m.n_frames // 2
        for lo, hi in ((0, half), (half, m.n_frames)):
            w.append_frames(
                m.frame_count[lo:hi],
                m.cam_timestamp_ns[lo:hi],
                m.host_time_ns[lo:hi],
                {k: v[lo:hi] for k, v in m.signals.items()},
                raw=None if raw is None else raw[lo:hi],
                raw_index=None if raw is None else np.arange(lo, hi),
            )
        w.append_stage(m.stage_poll_request_ns, m.stage_poll_reply_ns, m.stage_poll_position_um)
        if m.z_um is not None:
            w.write_axis(m.z_um, m.valid, m.placed)
            w.write_processed(m.processed, {"method_used": "timestamp"})
            w.update_attrs(measurement_attrs(m))
