from __future__ import annotations

import time

import pytest

from oct_ui.core.models import CameraSettings, Roi
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.infrastructure.qt_threads import CameraWorker, ConnectWorker, StageWorker

SMALL = Roi(0, 0, 15, 15)


@pytest.fixture
def bench() -> SimulationBench:
    return SimulationBench(
        seed=2,
        stage_kwargs={"home_duration_s": 0.1, "accel_um_s2": 50_000.0},
        sample_latency_s=0.001,
    )


@pytest.fixture
def camera(bench):
    cam = bench.make_camera()
    cam.open()
    cam.apply(CameraSettings(exposure_ms=1.0, roi=SMALL))
    yield cam
    cam.close()


@pytest.fixture
def stage(bench):
    st = bench.make_stage()
    st.open()
    yield st
    st.close()


def test_camera_worker_decimates_display_but_feeds_consumer_all_frames(qtbot, camera):
    worker = CameraWorker(camera, display_rate_hz=20.0, stats_rate_hz=10.0)
    consumed: list[int] = []
    shown: list[int] = []
    worker.set_consumer(lambda f: consumed.append(f.frame_count))
    worker.frame_ready.connect(lambda f: shown.append(f.frame_count))
    worker.start()
    with qtbot.waitSignal(worker.stats_updated, timeout=3000) as blocker:
        pass
    worker.abort()
    assert worker.wait(3000)
    stats = blocker.args[0]
    assert stats["fps"] > 100 and stats["max_gray"] > 0 and "saturated_pct" in stats
    assert len(consumed) > 5 * max(len(shown), 1)
    assert consumed == sorted(consumed)
    assert len(shown) <= 0.5 * len(consumed)


def test_camera_worker_apply_settings_returns_actual_values(qtbot, camera):
    worker = CameraWorker(camera, display_rate_hz=20.0)
    worker.start()
    with qtbot.waitSignal(worker.settings_applied, timeout=3000) as blocker:
        worker.apply_settings(CameraSettings(exposure_ms=2.0, roi=Roi(100, 100, 355, 355)))
    actual, limits = blocker.args
    assert actual.roi.x0 == 96 and actual.exposure_ms == 2.0
    assert limits["max_fps"] > 100 and limits["exposure_range_ms"][0] < 1.0
    worker.abort()
    assert worker.wait(3000)


def test_camera_worker_reports_failure(qtbot, camera):
    def boom(timeout_s: float = 0.1):
        raise RuntimeError("usb unplugged")

    camera.read_frame = boom
    worker = CameraWorker(camera)
    with qtbot.waitSignal(worker.failed, timeout=3000) as blocker:
        worker.start()
    assert "usb unplugged" in blocker.args[0]
    assert worker.wait(3000)


def test_stage_worker_polls_and_executes_commands(qtbot, stage):
    worker = StageWorker(stage, poll_idle_s=0.02, poll_moving_s=0.01)
    statuses = []
    worker.status_updated.connect(statuses.append)
    worker.start()
    qtbot.waitUntil(lambda: len(statuses) >= 3, timeout=2000)
    assert not statuses[-1].is_homed
    worker.home()
    qtbot.waitUntil(lambda: statuses[-1].is_homed, timeout=3000)
    worker.set_velocity(2600.0)
    worker.move_to(300.0)
    qtbot.waitUntil(lambda: statuses[-1].is_moving, timeout=2000)
    qtbot.waitUntil(
        lambda: not statuses[-1].is_moving and statuses[-1].position_um > 299, timeout=5000
    )
    worker.abort()
    assert worker.wait(3000)


def test_stage_worker_reports_failed_command(qtbot, stage):
    worker = StageWorker(stage, poll_idle_s=0.02)
    worker.start()
    with qtbot.waitSignal(worker.command_failed, timeout=2000) as blocker:
        worker.move_to(99_999.0)
    assert "outside" in blocker.args[0]
    worker.abort()
    assert worker.wait(3000)


def test_stage_worker_fast_sampling_records_stamped_samples(qtbot, stage):
    worker = StageWorker(stage, poll_idle_s=0.02)
    worker.start()
    worker.home().result(timeout=2)
    qtbot.waitUntil(
        lambda: worker.last_status is not None and worker.last_status.is_homed, timeout=3000
    )
    worker.set_velocity(1000.0)
    worker.start_sampling()
    worker.move_to(100.0)
    time.sleep(0.4)
    samples = worker.stop_sampling()
    worker.abort()
    assert worker.wait(3000)
    assert len(samples) > 50
    times = [s.t_ns for s in samples]
    assert times == sorted(times)
    assert all(s.t_reply_ns >= s.t_request_ns for s in samples)
    assert samples[-1].position_um > samples[0].position_um


def test_connect_worker_reports_per_device_errors(qtbot, bench):
    cam, st = bench.make_camera(), bench.make_stage()

    def fail() -> None:
        raise OSError("no usb")

    cam.open = fail
    worker = ConnectWorker(cam, st)
    with qtbot.waitSignal(worker.finished_connecting, timeout=3000) as blocker:
        worker.start()
    result = blocker.args[0]
    assert "no usb" in result.camera_error and result.stage_error is None
    assert st.is_open
    worker.wait(1000)


def test_camera_worker_monitor_runs_next_to_the_consumer(qtbot, camera):
    worker = CameraWorker(camera, display_rate_hz=20.0)
    consumed, monitored = [], []
    worker.set_consumer(lambda f: consumed.append(f.frame_count))
    worker.set_monitor(lambda f: monitored.append(f.frame_count))
    worker.start()
    qtbot.waitUntil(lambda: len(monitored) > 20, timeout=3000)
    worker.set_consumer(None)  # a scan ending must not stop the monitor
    n = len(monitored)
    qtbot.waitUntil(lambda: len(monitored) > n + 10, timeout=3000)
    worker.set_monitor(None)
    worker.abort()
    assert worker.wait(3000)
    assert monitored[: len(consumed)] == consumed[: len(monitored)]
    assert monitored == sorted(monitored)


def test_stage_worker_position_at_interpolates_polled_positions(qtbot, stage):
    worker = StageWorker(stage, poll_idle_s=0.02, poll_moving_s=0.01)
    assert worker.position_at(time.perf_counter_ns()) is None
    worker.start()
    worker.home().result(timeout=2)
    qtbot.waitUntil(
        lambda: worker.last_status is not None and worker.last_status.is_homed, timeout=3000
    )
    worker.set_velocity(1000.0)
    worker.move_to(200.0)
    qtbot.waitUntil(lambda: worker.last_status.is_moving, timeout=2000)
    time.sleep(0.15)
    t0 = time.perf_counter_ns()
    mid = worker.position_at(t0 - 20_000_000)  # 20 ms ago
    now = worker.position_at(t0)
    assert mid is not None and now is not None and now > mid
    # the mock kinematics give the true position for comparison
    truth = stage._kin.position_at(t0 * 1e-9)
    assert abs(now - truth) < 20.0  # status staleness at 1000 um/s: a few ms -> a few um
    assert worker.position_at(t0 + 5_000_000_000) is None  # too far past the newest poll
    worker.abort()
    assert worker.wait(3000)


def test_position_at_holds_at_rest_and_extrapolates_while_moving(stage):
    worker = StageWorker(stage)
    worker._recent.extend([(10.0, 100.0, True), (10.1, 90.0, True), (10.2, 90.0, False)])
    ns = lambda t: t * 1e9  # noqa: E731
    assert worker.position_at(ns(10.05)) == pytest.approx(95.0)  # interpolated
    assert worker.position_at(ns(10.4)) == 90.0  # at rest after the newest poll: held
    worker._recent.clear()
    worker._recent.extend([(10.0, 100.0, True), (10.1, 90.0, True)])
    assert worker.position_at(ns(10.15)) == pytest.approx(85.0)  # still moving: extrapolated
