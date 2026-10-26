from __future__ import annotations

import numpy as np
import pytest
from synth_data import (
    CAM_T0_NS,
    HOST_T0_NS,
    make_timestamp_scan,
    quantise_counts,
    rms_nm,
    stage_trajectory,
)

from oct_ui.core.correlation import (
    assign_hw_trigger,
    assign_nominal,
    assign_timestamp,
    detect_missed_frames,
    estimate_sync_offset,
    fit_clock_mapping,
    fit_trajectory,
)
from oct_ui.core.models import (
    STAGE_NM_PER_COUNT,
    CorrelationMethod,
    ScanDirection,
    TriggerSettings,
)


def _assign(scan, **kwargs):
    return assign_timestamp(
        scan.frame_count,
        scan.cam_ns,
        scan.host_ns,
        scan.stage_t_ns,
        scan.stage_pos_um,
        scan.exposure_ms,
        sync_offset_ns=kwargs.pop("sync_offset_ns", scan.sync_offset_ns),
        **kwargs,
    )


def test_clock_mapping_recovers_drift_and_lower_envelope():
    rng = np.random.default_rng(0)
    cam = CAM_T0_NS + np.arange(1000) * 6.06e6
    true_host = HOST_T0_NS + (cam - CAM_T0_NS) * (1 + 50e-6)
    latency = 0.2e6 + np.minimum(rng.exponential(0.4e6, cam.size), 1.8e6)
    mapping = fit_clock_mapping(cam, true_host + latency)
    assert mapping.drift_ppm == pytest.approx(50.0, abs=3.0)
    assert np.max(np.abs(mapping(cam) - (true_host + 0.2e6))) < 30e3  # < 30 us


def test_clock_mapping_ignores_nan_and_unsorted():
    cam = np.array([3.0, 1.0, np.nan, 2.0, 4.0]) * 1e6
    host = cam + 5e5
    mapping = fit_clock_mapping(cam, host)
    assert mapping(2e6) == pytest.approx(2.5e6, abs=1.0)


def test_trajectory_fit_metrics():
    scan = make_timestamp_scan()
    traj = fit_trajectory(scan.stage_t_ns, scan.stage_pos_um)
    assert traj.velocity_mean_um_s == pytest.approx(15.0, rel=0.02)
    assert 0.012 < traj.velocity_ripple_rel < 0.04  # true value: 3 % / sqrt(2)
    assert 3.0 < traj.residual_rms_nm < 30.0  # encoder quantisation is 29 nm / sqrt(12)
    outside = np.array([traj.t_min_ns - 1e6, traj.t_max_ns + 1e6])
    assert np.isnan(traj(outside)).all()


def test_trajectory_linear_fallback():
    t = HOST_T0_NS + np.array([0.0, 1.0, 2.0]) * 1e9
    traj = fit_trajectory(t, np.array([0.0, 10.0, 20.0]))
    assert traj(HOST_T0_NS + 1.5e9) == pytest.approx(15.0)
    assert traj.velocity_um_s(HOST_T0_NS + 0.5e9) == pytest.approx(10.0)


def test_detect_missed_frames_counter_and_times():
    counts = np.array([0, 1, 2, 5, 6, np.nan, 8.0])
    assert detect_missed_frames(counts).tolist() == [0, 0, 0, 2, 0, 0, 0]
    times = np.array([0, 1, 2, 4, 5, 6, 8.0]) * 1e6
    assert detect_missed_frames(None, times).tolist() == [0, 0, 0, 1, 0, 0, 1]


def test_timestamp_assignment_accuracy():
    scan = make_timestamp_scan()
    result = _assign(scan)
    assert result.method is CorrelationMethod.TIMESTAMP
    assert result.valid.all()
    assert rms_nm(result.z_um, scan.z_true_um) < 30.0
    assert result.quality.n_missed == scan.n_dropped
    assert result.quality.clock_drift_ppm == pytest.approx(50.0, abs=3.0)
    assert result.quality.velocity_mean_um_s == pytest.approx(15.0, rel=0.02)


def test_timestamp_assignment_backward_scan():
    scan = make_timestamp_scan(seed=5, sign=-1, z0_um=12_100.0)
    result = _assign(scan)
    assert rms_nm(result.z_um, scan.z_true_um) < 30.0
    assert result.quality.velocity_mean_um_s < 0


def test_frames_outside_stage_span_are_invalid():
    scan = make_timestamp_scan()
    cut = scan.stage_t_ns < scan.stage_t_ns[0] + 3.0e9
    result = assign_timestamp(
        scan.frame_count,
        scan.cam_ns,
        scan.host_ns,
        scan.stage_t_ns[cut],
        scan.stage_pos_um[cut],
        scan.exposure_ms,
        sync_offset_ns=scan.sync_offset_ns,
    )
    assert 0 < result.valid.sum() < result.valid.size
    assert np.isnan(result.z_um[~result.valid]).all()
    assert any(note.startswith("frames_outside_stage_span") for note in result.quality.notes)


def test_host_time_fallback_without_camera_timestamps():
    scan = make_timestamp_scan()
    result = assign_timestamp(
        None,
        None,
        scan.host_ns,
        scan.stage_t_ns,
        scan.stage_pos_um,
        scan.exposure_ms,
        sync_offset_ns=scan.sync_offset_ns - 0.4e6,
    )
    assert "host_time_fallback" in result.quality.notes
    assert rms_nm(result.z_um, scan.z_true_um) < 100.0  # latency jitter dominates


def test_sync_offset_round_trip_forward_backward():
    peak_um = 12_000.0
    scans = {
        1: make_timestamp_scan(seed=2, sign=1, z0_um=11_950.0),
        -1: make_timestamp_scan(seed=3, sign=-1, z0_um=12_050.0),
    }
    peaks = {}
    for sign, scan in scans.items():
        z_assigned = _assign(scan, sync_offset_ns=0.0).z_um
        peaks[sign] = peak_um + np.mean(z_assigned - scan.z_true_um)  # position shift of a feature
    offset_ns = estimate_sync_offset(peaks[1], peaks[-1], 15.0)
    assert offset_ns == pytest.approx(scans[1].sync_offset_ns, abs=60e3)


def test_estimate_sync_offset_sign_convention():
    # frame time 100 us too early: forward result shifted by -v*d, backward by +v*d
    v, d_ns = 20.0, 100e3
    assert estimate_sync_offset(-v * d_ns * 1e-9, +v * d_ns * 1e-9, v) == pytest.approx(d_ns)


def _hw_scan(n_pulses=400, drop=(120, 250), forward=True, step_counts=3, seed=7):
    rng = np.random.default_rng(seed)
    step_um = step_counts * STAGE_NM_PER_COUNT * 1e-3
    sign = 1 if forward else -1
    start = 11_950.0 if forward else 12_050.0
    t = np.linspace(0, 3.0, 300_000)
    z = stage_trajectory(t, start, 15.0, 0.03, 1.3, sign)
    targets = start + sign * np.arange(n_pulses) * step_um
    t_pulse = np.interp(targets, z if forward else z[::-1], t if forward else t[::-1])
    keep = np.ones(n_pulses, dtype=bool)
    keep[list(drop)] = False
    cam = CAM_T0_NS + t_pulse * 1e9 + rng.normal(0, 5e3, n_pulses)
    host = HOST_T0_NS + t_pulse * 1e9 + 1e6 + rng.exponential(0.4e6, n_pulses)
    trigger = TriggerSettings(start, step_counts, n_pulses, forward=forward)
    return trigger, cam[keep], host[keep], targets, keep


@pytest.mark.parametrize("forward", [True, False])
def test_hw_trigger_repairs_missed_pulses(forward):
    trigger, cam, host, targets, keep = _hw_scan(forward=forward)
    result = assign_hw_trigger(
        len(cam),
        trigger,
        frame_count=np.arange(len(cam), dtype=float),
        cam_timestamp_ns=cam,
        host_time_ns=host,
    )
    assert result.method is CorrelationMethod.HW_TRIGGER
    assert result.quality.n_missed == 2
    assert result.valid.all()
    np.testing.assert_allclose(result.z_um, targets[keep], atol=1e-9)


def test_hw_trigger_counter_gap_and_host_time_only():
    trigger, cam, host, targets, keep = _hw_scan()
    counts = np.flatnonzero(keep).astype(float)  # camera counter skips nothing: frames lost on USB
    result = assign_hw_trigger(len(cam), trigger, frame_count=counts)
    np.testing.assert_allclose(result.z_um, targets[keep], atol=1e-9)
    result = assign_hw_trigger(len(cam), trigger, host_time_ns=host)
    np.testing.assert_allclose(result.z_um, targets[keep], atol=1e-9)


def test_hw_trigger_trailing_and_excess_frames():
    trigger, cam, host, targets, keep = _hw_scan(drop=())
    short = assign_hw_trigger(300, trigger, cam_timestamp_ns=cam[:300])
    assert short.quality.n_missed == 100
    long = assign_hw_trigger(
        len(cam), TriggerSettings(trigger.start_um, 3, 350), cam_timestamp_ns=cam
    )
    assert long.valid.sum() == 350
    assert np.isnan(long.z_um[350:]).all()


def test_hw_trigger_stage_cross_check():
    trigger, cam, host, targets, keep = _hw_scan()
    t_s = np.arange(0, 3.0, 0.02)
    stage_pos = quantise_counts(stage_trajectory(t_s, trigger.start_um, 15.0, 0.03, 1.3))
    result = assign_hw_trigger(
        len(cam),
        trigger,
        cam_timestamp_ns=cam,
        host_time_ns=host,
        stage_t_ns=HOST_T0_NS + t_s * 1e9,
        stage_pos_um=stage_pos,
    )
    assert result.extras["stage_check_rms_nm"] < 60.0


@pytest.mark.parametrize("forward", [True, False])
def test_hw_trigger_shifts_positions_to_the_exposure_centre(forward):
    """The pulse marks the exposure start; the frame position is v * T / 2 further along."""
    trigger, cam, host, targets, keep = _hw_scan(forward=forward, drop=())
    speed_um_s = trigger.step_nm * 1e-3 / float(np.median(np.diff(cam)) * 1e-9)
    result = assign_hw_trigger(len(cam), trigger, cam_timestamp_ns=cam, exposure_ms=0.5)
    shift_um = (1 if forward else -1) * speed_um_s * 0.25e-3
    assert result.extras["exposure_shift_nm"] == pytest.approx(shift_um * 1e3, rel=0.02)
    np.testing.assert_allclose(result.z_um - targets, shift_um, atol=2e-3 * abs(shift_um))
    # fallback velocity without usable timestamps
    fallback = assign_hw_trigger(
        len(cam), trigger, host_time_ns=host, exposure_ms=0.5, velocity_um_s=100.0
    )
    assert fallback.extras["exposure_shift_nm"] == pytest.approx(
        (1 if forward else -1) * 100.0 * 0.25e-3 * 1e3
    )
    assert (
        assign_hw_trigger(len(cam), trigger, cam_timestamp_ns=cam).extras["exposure_shift_nm"]
        == 0.0
    )


def test_nominal_is_worse_than_timestamp_under_ripple():
    scan = make_timestamp_scan(dropped=())
    nominal = assign_nominal(
        len(scan.z_true_um), scan.z_true_um[0], 15.0, 165.0, ScanDirection.FORWARD
    )
    stamped = _assign(scan)
    assert nominal.method is CorrelationMethod.NOMINAL
    err_nominal = rms_nm(nominal.z_um, scan.z_true_um)
    err_stamped = rms_nm(stamped.z_um, scan.z_true_um)
    assert err_nominal > 45.0
    assert err_nominal > 2.0 * err_stamped


def test_nominal_backward():
    result = assign_nominal(4, 100.0, 10.0, 5.0, ScanDirection.BACKWARD)
    np.testing.assert_allclose(result.z_um, [100.0, 98.0, 96.0, 94.0])


def test_clock_mapping_rejects_implausible_drift_from_startup_lag():
    """A host that lags at the start and catches up looks like -2 % drift; slope must stay 1."""
    n = 400
    cam = CAM_T0_NS + np.arange(n) * 0.55e6
    lag = 0.3e6 + 8e6 * np.exp(-np.arange(n) / 60.0)
    mapping = fit_clock_mapping(cam, HOST_T0_NS + (cam - CAM_T0_NS) + lag)
    assert mapping.slope == 1.0 and mapping.drift_ppm == 0.0
    assert mapping(cam[-1]) - (HOST_T0_NS + cam[-1] - CAM_T0_NS) == pytest.approx(0.3e6, abs=0.05e6)
