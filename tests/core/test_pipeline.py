from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from oct_ui.core.models import (
    CameraLimits,
    CorrelationMethod,
    EnvelopeMethod,
    Measurement,
    ProcessingSettings,
    ScanDirection,
    ScanMode,
    ScanSettings,
)
from oct_ui.core.pipeline import (
    available_methods,
    correlate,
    evaluate,
    process_signal,
    sorted_valid,
)
from oct_ui.core.scan_planning import plan_scan
from oct_ui.core.serialization import (
    plan_from_dict,
    plan_to_dict,
    processing_from_dict,
    processing_to_dict,
    quality_from_dict,
    quality_to_dict,
    settings_from_dict,
    settings_to_dict,
)

FPS = 1000.0
STEP_UM = 0.0875
V_UM_S = STEP_UM * FPS
PEAK_UM = 12_000.0
HOST0_NS = 5.0e12


def synthetic_measurement(
    direction: ScanDirection = ScanDirection.FORWARD,
    method: CorrelationMethod = CorrelationMethod.TIMESTAMP,
    lead_frames: int = 60,
) -> tuple[Measurement, np.ndarray]:
    """Constant-velocity scan over 11 996..12 004 um with pre-run; returns (m, true z)."""
    s = ScanSettings(
        ScanMode.A_SCAN,
        method,
        11_996.0,
        12_004.0,
        87.45,
        0.5,
        pixel=(640, 512),
        direction=direction,
        prerun_um=4.0,
    )
    plan = dataclasses.replace(
        plan_scan(s, CameraLimits()), velocity_um_s=V_UM_S, frame_rate_fps=FPS
    )
    sign = 1.0 if direction is ScanDirection.FORWARD else -1.0
    z0 = s.start_um - 4.0 if sign > 0 else s.end_um + 4.0
    n = int(16.0 / STEP_UM) + 1
    t = np.arange(n) / FPS
    z_true = z0 + sign * V_UM_S * t
    host = HOST0_NS + t * 1e9 + 0.3e6  # constant 0.3 ms latency (no sync offset applied)
    cam = 2.0e11 + t * 1e9
    poll_t = np.arange(-0.02, t[-1] + 0.05, 0.01)
    poll_z = z0 + sign * V_UM_S * np.clip(poll_t, 0.0, None)
    sig = 200.0 + 60.0 * np.exp(-4 * np.log(2) * ((z_true - PEAK_UM) / 1.5) ** 2) * np.cos(
        4 * np.pi * (z_true - PEAK_UM) / 0.6
    )
    sig = sig + np.random.default_rng(3).normal(0, 0.5, n)
    m = Measurement(
        settings=s,
        plan=plan,
        frame_count=np.arange(n, dtype=np.int64),
        cam_timestamp_ns=cam,
        host_time_ns=host.astype(np.int64),
        signals={"pixel": sig, "region_mean": sig},
        stage_poll_request_ns=((HOST0_NS + poll_t * 1e9) - 1e5).astype(np.int64),
        stage_poll_reply_ns=((HOST0_NS + poll_t * 1e9) + 1e5).astype(np.int64),
        stage_poll_position_um=np.round(poll_z / 0.02915) * 0.02915,
        attrs={"camera_settings": {"exposure_ms": 0.5}},
    )
    return m, z_true


def test_timestamp_correlation_follows_the_stage():
    m, z_true = synthetic_measurement()
    out = evaluate(m, CorrelationMethod.TIMESTAMP, sync_offset_ns=-0.55e6)
    assert out.method_used is CorrelationMethod.TIMESTAMP
    err = out.z_um - z_true
    assert np.sqrt(np.mean(err**2)) < 0.04
    assert out.valid.sum() == pytest.approx(8.0 / STEP_UM, abs=3)
    assert out.placed.all()
    z, env = sorted_valid(out)
    assert abs(z[np.argmax(env)] - PEAK_UM) < 0.3
    assert out.quality is not None and out.quality.n_missed == 0


@pytest.mark.parametrize("direction", list(ScanDirection))
def test_nominal_uses_first_frame_at_scan_start(direction):
    m, z_true = synthetic_measurement(direction, CorrelationMethod.NOMINAL)
    out = evaluate(m, CorrelationMethod.NOMINAL)
    assert np.sqrt(np.mean((out.z_um - z_true) ** 2)) < 0.05
    assert out.method_used is CorrelationMethod.NOMINAL


def test_backward_scan_processing_sorts_by_position():
    m, _ = synthetic_measurement(ScanDirection.BACKWARD)
    out = evaluate(m, CorrelationMethod.TIMESTAMP, sync_offset_ns=-0.55e6)
    z, env = sorted_valid(out)
    assert np.all(np.diff(z) > 0)
    assert abs(z[np.argmax(env)] - PEAK_UM) < 0.3


@pytest.mark.parametrize("method", list(EnvelopeMethod))
def test_all_envelope_methods_find_the_peak(method):
    m, _ = synthetic_measurement()
    proc = ProcessingSettings(envelope_method=method)
    out = evaluate(m, CorrelationMethod.TIMESTAMP, proc, sync_offset_ns=-0.55e6)
    z, env = sorted_valid(out)
    assert abs(z[np.argmax(env)] - PEAK_UM) < 0.4
    assert 0.5 * 60.0 < env.max() < 1.3 * 60.0


def test_available_methods_depend_on_recorded_data():
    m, _ = synthetic_measurement()
    assert available_methods(m) == (CorrelationMethod.TIMESTAMP, CorrelationMethod.NOMINAL)
    no_stage = dataclasses.replace(
        m,
        stage_poll_request_ns=m.stage_poll_request_ns[:0],
        stage_poll_reply_ns=m.stage_poll_reply_ns[:0],
        stage_poll_position_um=m.stage_poll_position_um[:0],
    )
    assert available_methods(no_stage) == (CorrelationMethod.NOMINAL,)
    with pytest.raises(ValueError):
        correlate(no_stage, CorrelationMethod.TIMESTAMP)
    with pytest.raises(ValueError):
        correlate(m, CorrelationMethod.HW_TRIGGER)


def test_hw_trigger_assignment_from_trigger_settings():
    s = ScanSettings(
        ScanMode.A_SCAN,
        CorrelationMethod.HW_TRIGGER,
        11_996.0,
        12_004.0,
        87.45,
        0.5,
        pixel=(640, 512),
    )
    plan = plan_scan(s, CameraLimits())
    assert plan.trigger is not None
    n = plan.n_frames
    m = Measurement(
        settings=s,
        plan=plan,
        frame_count=np.arange(n, dtype=np.int64),
        cam_timestamp_ns=np.arange(n) * 6e5 + 1e11,
        host_time_ns=(HOST0_NS + np.arange(n) * 6e5).astype(np.int64),
        signals={"region_mean": np.zeros(n), "pixel": np.zeros(n)},
        stage_poll_request_ns=np.empty(0, dtype=np.int64),
        stage_poll_reply_ns=np.empty(0, dtype=np.int64),
        stage_poll_position_um=np.empty(0),
    )
    assert CorrelationMethod.HW_TRIGGER in available_methods(m)
    out = correlate(m, CorrelationMethod.HW_TRIGGER)
    step_um = plan.trigger.step_nm * 1e-3
    # the pulse marks the exposure start: positions are shifted to the exposure centre
    shift_um = out.extras["exposure_shift_nm"] * 1e-3
    assert shift_um == pytest.approx(step_um / 0.6e-3 * 0.5 * 0.5e-3, rel=1e-3)  # v * T / 2
    assert out.z_um[0] == pytest.approx(11_996.0 + shift_um)
    assert np.allclose(np.diff(out.z_um), step_um)


def test_process_signal_too_few_frames_gives_nan():
    z = np.linspace(0, 1, 5)
    sig, env = process_signal(z, np.ones(5, bool), np.arange(5.0), 600.0, ProcessingSettings())
    assert np.isnan(sig).all() and np.isnan(env).all()


def test_process_b_scan_columns_independent():
    m, z_true = synthetic_measurement()
    lines = np.stack([m.signals["pixel"], 200 + 0 * m.signals["pixel"]], axis=1)
    mask = np.ones(len(z_true), bool)
    sig, env = process_signal(z_true, mask, lines, 600.0, ProcessingSettings())
    assert sig.shape == lines.shape
    assert env[:, 0].max() > 40 and env[:, 1].max() < 1e-6


def test_serialization_round_trip():
    m, _ = synthetic_measurement()
    out = evaluate(m, CorrelationMethod.TIMESTAMP, sync_offset_ns=-0.55e6)
    assert settings_from_dict(settings_to_dict(m.settings)) == m.settings
    assert plan_from_dict(plan_to_dict(m.plan), m.settings) == m.plan
    assert quality_from_dict(quality_to_dict(out.quality)) == out.quality
    proc = ProcessingSettings(envelope_method=EnvelopeMethod.HILBERT, a_scan_source="pixel")
    assert processing_from_dict(processing_to_dict(proc)) == proc
    assert processing_from_dict(None) == ProcessingSettings()


def test_velocity_statistics_judge_only_the_scan_range():
    m, z_true = synthetic_measurement()
    out = evaluate(m, CorrelationMethod.TIMESTAMP, sync_offset_ns=-0.55e6)
    assert out.quality.velocity_mean_um_s == pytest.approx(V_UM_S, rel=0.02)
    assert out.quality.velocity_ripple_rel < 0.01  # perfectly constant simulated stage
    from oct_ui.core.pipeline import velocity_statistics

    t_ns = np.arange(len(z_true)) * 1e6
    omega = 2 * np.pi * 7.0  # 2 % velocity ripple at 7 Hz
    wobble = z_true + 0.02 * V_UM_S / omega * np.sin(omega * t_ns * 1e-9)
    mean, ripple = velocity_statistics(wobble, t_ns, np.ones(len(z_true), bool))
    assert mean == pytest.approx(V_UM_S, rel=0.05) and 0.005 < ripple < 0.03
    assert velocity_statistics(z_true, t_ns, np.zeros(len(z_true), bool)) is None


def test_serialization_round_trip_keeps_the_signal_source():
    from dataclasses import replace

    from oct_ui.core.models import Roi, ScanSource

    m, _ = synthetic_measurement()
    s = replace(m.settings, source=ScanSource.ROI, region=Roi(10, 20, 109, 59))
    assert settings_from_dict(settings_to_dict(s)) == s
    plan = replace(m.plan, settings=s, region=Roi(10, 20, 109, 59))
    assert plan_from_dict(plan_to_dict(plan), s) == plan
    # files written before the source existed load with the defaults
    old = settings_to_dict(m.settings)
    del old["source"], old["region"]
    assert settings_from_dict(old).source is ScanSource.DEFAULT
