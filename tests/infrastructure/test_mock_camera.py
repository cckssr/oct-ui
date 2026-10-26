from __future__ import annotations

import time

import numpy as np
import pytest

from oct_ui.core.models import CameraSettings, Roi, TriggerSettings
from oct_ui.core.simulation import Reflector, SimulatedWorld, render_frame
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.infrastructure.mocks.render import render_fast

SMALL = Roi(0, 0, 15, 15)


@pytest.fixture
def bench() -> SimulationBench:
    return SimulationBench(
        seed=3, stage_kwargs={"home_duration_s": 0.05, "accel_um_s2": 50_000.0}, sample_latency_s=0
    )


@pytest.fixture
def devices(bench):
    cam, st = bench.make_camera(), bench.make_stage()
    cam.open()
    st.open()
    st.home()
    st.wait_until_stopped(2.0)
    yield cam, st
    cam.close()
    st.close()


def _grab(cam, n: int, timeout_s: float = 3.0):
    frames = []
    end = time.perf_counter() + timeout_s
    while len(frames) < n and time.perf_counter() < end:
        f = cam.read_frame(0.1)
        if f is not None:
            frames.append(f)
    return frames


def test_apply_snaps_roi_and_clamps_exposure(devices):
    cam, _ = devices
    actual = cam.apply(CameraSettings(exposure_ms=5000.0, roi=Roi(100, 100, 871, 611)))
    assert actual.roi.x0 % 16 == 0 and actual.roi.width % 16 == 0
    assert actual.roi.contains(100, 100) or actual.roi.x0 <= 100
    assert actual.exposure_ms == cam.exposure_range_ms()[1]
    assert cam.settings == actual
    full = cam.apply(CameraSettings(exposure_ms=3.0))
    assert full.roi == Roi(0, 0, 1279, 1023)


def test_max_frame_rate_model(devices):
    cam, _ = devices
    cam.apply(CameraSettings(exposure_ms=1.0))
    assert cam.max_frame_rate_fps() == pytest.approx(165.0, rel=0.02)
    cam.apply(CameraSettings(exposure_ms=0.1, roi=SMALL))
    assert cam.max_frame_rate_fps() > 3000.0
    cam.apply(CameraSettings(exposure_ms=10.0, roi=SMALL))
    assert cam.max_frame_rate_fps() == pytest.approx(100.0, rel=0.01)


def test_frame_rate_control_limits_rate(devices):
    cam, _ = devices
    actual = cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL, frame_rate_fps=100.0))
    assert actual.frame_rate_fps == 100.0
    cam.start()
    t0 = time.perf_counter()
    frames = _grab(cam, 30)
    rate = len(frames) / (time.perf_counter() - t0)
    cam.stop()
    assert 80.0 < rate < 105.0


def test_frames_have_counter_and_monotonic_timestamps(devices):
    cam, _ = devices
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL))
    cam.start()
    frames = _grab(cam, 60)
    cam.stop()
    assert len(frames) == 60
    assert [f.frame_count for f in frames] == list(range(60))
    cam_ts = np.array([f.cam_timestamp_ns for f in frames])
    host_ts = np.array([f.host_time_ns for f in frames])
    assert np.all(np.diff(cam_ts) > 0) and np.all(np.diff(host_ts) > 0)
    # host arrival is later than the (mapped) camera exposure start: positive latency only
    offset, drift_ppm, ref = cam.clock_params
    mapped = ref + (cam_ts - offset) / (1 + drift_ppm * 1e-6)
    assert np.all(host_ts - mapped > 0)
    assert frames[0].image.shape == cam.settings.roi.shape
    assert frames[0].image.dtype == np.uint16
    assert frames[0].roi == cam.settings.roi


def test_read_frame_times_out_when_idle_and_untriggered(devices):
    cam, _ = devices
    assert cam.read_frame(0.05) is None  # not started
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL, hw_trigger=True))
    cam.start()
    t0 = time.perf_counter()
    assert cam.read_frame(0.1) is None  # no pulses
    assert 0.09 < time.perf_counter() - t0 < 0.5
    cam.stop()


def test_finite_acquisition_stops_after_n_frames(devices):
    cam, _ = devices
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL))
    cam.start(frames=5)
    frames = _grab(cam, 10, timeout_s=0.5)
    assert len(frames) == 5
    assert cam.stream_stats["frames_complete"] == 5


def test_slow_consumer_drops_frames_visible_in_counter(bench, devices):
    cam, _ = devices
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL))
    cam.start()
    cam.read_frame(0.1)
    time.sleep(0.4)  # consumer stalls longer than the buffer holds
    f = cam.read_frame(0.1)
    cam.stop()
    assert f is not None and f.frame_count > 1
    assert cam.stream_stats["frames_dropped_by_consumer"] > 0


def test_hw_trigger_exactly_one_frame_per_pulse(bench, devices):
    cam, st = devices
    st.set_velocity(2000.0)
    st.move_to(100.0)
    st.wait_until_stopped(2.0)
    st.set_velocity(40.0)
    cam.apply(CameraSettings(exposure_ms=0.5, roi=SMALL, hw_trigger=True))
    cam.start()
    n_pulses = 12
    trig = TriggerSettings(start_um=100.5, step_counts=10, num_pulses=n_pulses)  # 291.5 nm
    st.configure_trigger(trig)
    st.move_to(110.0)  # ~9.5 um ahead: enough travel for all pulses
    frames = _grab(cam, n_pulses + 5, timeout_s=1.0)
    cam.stop()
    assert len(frames) == n_pulses
    assert bench.trigger.total() == n_pulses
    assert [f.frame_count for f in frames] == list(range(n_pulses))
    stats = cam.stream_stats
    assert stats["frames_complete"] == n_pulses and stats["triggers_ignored"] == 0
    # exposure-mid stage positions follow the trigger grid (plus <= v * exposure of motion)
    z = np.array([zt for _, _, zt in cam.truth])
    expected = 100.5 + np.arange(n_pulses) * trig.step_nm * 1e-3
    assert np.all(z - expected > -0.05) and np.all(z - expected < 0.1)
    assert np.all(np.diff(z) > 0.25) and np.all(np.diff(z) < 0.33)


def test_trigger_during_exposure_is_ignored(bench, devices):
    cam, st = devices
    st.set_velocity(2000.0)
    st.move_to(100.0)
    st.wait_until_stopped(2.0)
    st.set_velocity(1000.0)
    cam.apply(CameraSettings(exposure_ms=2.0, roi=SMALL, hw_trigger=True))
    cam.start()
    st.configure_trigger(TriggerSettings(start_um=100.5, step_counts=1, num_pulses=20))
    st.move_to(101.5)
    _grab(cam, 30, timeout_s=0.8)
    cam.stop()
    assert cam.stream_stats["triggers_ignored"] > 0  # 29 nm at 1 mm/s = 29 us << 2 ms


def test_trigger_disabled_gives_no_pulses(bench, devices):
    cam, st = devices
    st.configure_trigger(TriggerSettings(start_um=100.0, step_counts=3, num_pulses=5))
    st.configure_trigger(None)
    st.move_to(120.0)
    st.wait_until_stopped(3.0)
    assert bench.trigger.total() == 0


def test_frame_content_follows_stage_position():
    """Fringe contrast appears only while the stage is near a reflector."""
    world = SimulatedWorld(reflectors=(Reflector(z_um=100.0, reflectivity=0.04),))
    bench = SimulationBench(
        world, seed=3, stage_kwargs={"home_duration_s": 0.05, "accel_um_s2": 50_000.0}
    )
    cam, st = bench.make_camera(), bench.make_stage()
    cam.open()
    st.open()
    st.home()
    st.wait_until_stopped(2.0)
    st.set_velocity(2000.0)
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL))
    cam.start()
    far = np.std([f.image.mean() for f in _grab(cam, 30)])  # stage at 0 um
    cam.stop()
    st.move_to(99.5)
    st.wait_until_stopped(2.0)
    st.set_velocity(20.0)
    st.move_to(100.5)
    cam.start()
    near = np.std([f.image.mean() for f in _grab(cam, 80)])
    cam.stop()
    st.stop()
    assert near > 5 * far


def test_decimated_render_matches_exact_render():
    bench = SimulationBench(seed=0)
    roi = Roi(0, 0, 1279, 1023)
    rng = np.random.default_rng(0)
    exact = render_frame(bench.world, 12_000.0, roi, 3.0, 0.0, rng).astype(float)
    fast = render_fast(bench.world, 12_000.0, roi, 3.0, 0.0, rng).astype(float)
    assert fast.shape == exact.shape
    assert abs(fast.mean() - exact.mean()) < 0.03 * exact.mean()


def test_small_roi_is_rendered_exactly():
    bench = SimulationBench(seed=0)
    a = render_fast(bench.world, 12_000.0, SMALL, 3.0, 0.0, np.random.default_rng(5))
    b = render_frame(bench.world, 12_000.0, SMALL, 3.0, 0.0, np.random.default_rng(5))
    assert np.array_equal(a, b)
