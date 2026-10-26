from __future__ import annotations

import time

import numpy as np
import pytest

from oct_ui.core.models import STAGE_NM_PER_COUNT, TriggerSettings
from oct_ui.infrastructure.devices.base import CameraDevice, DeviceError, StageDevice
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.infrastructure.mocks.kinematics import StageKinematics, Trajectory


@pytest.fixture
def bench() -> SimulationBench:
    return SimulationBench(
        seed=1, stage_kwargs={"home_duration_s": 0.2, "accel_um_s2": 20_000.0}, sample_latency_s=0
    )


@pytest.fixture
def stage(bench):
    st = bench.make_stage()
    st.open()
    yield st
    st.close()


def test_mocks_implement_protocols(bench):
    assert isinstance(bench.make_stage(), StageDevice)
    assert isinstance(bench.make_camera(), CameraDevice)


def test_homing_takes_time_and_zeroes_position(stage):
    assert not stage.status().is_homed
    stage.home()
    s = stage.status()
    assert s.is_homing and s.is_moving and not s.is_homed
    assert stage.wait_until_stopped(2.0)
    s = stage.status()
    assert s.is_homed and not s.is_homing and s.position_um == 0.0


def test_move_reaches_target_and_is_quantised(stage):
    stage.home()
    stage.wait_until_stopped(2.0)
    stage.set_velocity(2000.0)
    stage.move_to(123.456)
    assert stage.status().is_moving
    assert stage.wait_until_stopped(2.0)
    pos = stage.status().position_um
    counts = pos * 1e3 / STAGE_NM_PER_COUNT
    assert counts == pytest.approx(round(counts), abs=1e-6)
    assert abs(pos - 123.456) <= 0.5 * STAGE_NM_PER_COUNT * 1e-3 + 1e-9


def test_trapezoid_profile_peak_velocity_and_duration():
    kin = StageKinematics(
        accel_um_s2=1000.0, velocity_um_s=500.0, ripple_rel=0.0, initial_um=0.0, home_duration_s=0
    )
    kin.move_to(1000.0)
    traj = kin._traj
    # ramp 0.5 s (125 um) + cruise (750 um / 500 = 1.5 s) + ramp 0.5 s
    assert traj.duration_s == pytest.approx(2.5, rel=1e-9)
    t = traj.t0 + np.linspace(0, traj.duration_s, 2001)
    pos, vel = traj.evaluate(t)
    assert vel.max() == pytest.approx(500.0, rel=1e-9)
    assert pos[-1] == pytest.approx(1000.0, abs=1e-9)
    assert np.all(np.diff(pos) >= -1e-12)


def test_triangular_profile_for_short_move():
    kin = StageKinematics(accel_um_s2=1000.0, velocity_um_s=2000.0, ripple_rel=0.0, initial_um=0.0)
    kin.move_to(100.0)
    traj = kin._traj
    assert traj.duration_s == pytest.approx(2 * np.sqrt(100.0 / 1000.0))
    vel = traj.evaluate(traj.t0 + traj.starts)[1]
    assert vel.max() == pytest.approx(np.sqrt(1000.0 * 100.0))


def test_velocity_ripple_is_about_two_percent():
    kin = StageKinematics(
        accel_um_s2=50_000.0, velocity_um_s=1000.0, ripple_rel=0.02, initial_um=0.0
    )
    kin.move_to(2000.0)
    traj = kin._traj
    t = traj.t0 + np.linspace(0.5, 1.5, 4000)  # cruise phase
    vel = traj.evaluate(t)[1]
    assert (vel.max() - vel.min()) / 1000.0 == pytest.approx(0.04, abs=0.005)


def test_stop_decelerates_and_keeps_position(stage):
    stage.home()
    stage.wait_until_stopped(2.0)
    stage.set_velocity(2000.0)
    stage.move_to(2000.0)
    time.sleep(0.2)
    stage.stop()
    assert stage.wait_until_stopped(2.0)
    pos = stage.status().position_um
    assert 0.0 < pos < 2000.0
    time.sleep(0.05)
    assert stage.status().position_um == pos


def test_jog_runs_to_limit_until_stopped(stage):
    stage.home()
    stage.wait_until_stopped(2.0)
    stage.jog(+1)
    assert stage.status().is_moving
    stage.stop()
    stage.wait_until_stopped(2.0)
    assert stage.status().position_um < 25_000.0


def test_move_outside_limits_raises(stage):
    with pytest.raises(DeviceError):
        stage.move_to(30_000.0)
    with pytest.raises(DeviceError):
        stage.move_to(-1.0)


def test_move_during_homing_rejected(stage):
    stage.home()
    with pytest.raises(DeviceError):
        stage.move_to(10.0)


def test_sample_is_stamped_and_monotonic(bench, stage):
    stage.home()
    stage.wait_until_stopped(2.0)
    stage.move_to(500.0)
    samples = [stage.sample() for _ in range(5)]
    for s in samples:
        assert s.t_reply_ns >= s.t_request_ns
    assert [s.t_ns for s in samples] == sorted(s.t_ns for s in samples)


def test_position_readable_from_threads(bench, stage):
    import threading

    stage.home()
    stage.wait_until_stopped(2.0)
    stage.move_to(1000.0)
    results: list[float] = []

    def reader() -> None:
        for _ in range(50):
            results.append(stage.status().position_um)

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 200 and all(0.0 <= r <= 1000.0 for r in results)


def test_trajectory_crossing_times_forward_and_backward():
    traj = Trajectory.build(0.0, 0.0, 0.0, [(1.0, 10.0), (1.0, -10.0)])  # 0 -> 10 um
    t = traj.crossing_times(np.array([1.0, 5.0, 9.0, 11.0]), forward=True)
    assert len(t) == 3
    assert traj.evaluate(t)[0] == pytest.approx([1.0, 5.0, 9.0], abs=1e-9)
    assert traj.crossing_times(np.array([5.0]), forward=False).size == 0


def test_configure_trigger_requires_open(bench):
    st = bench.make_stage()
    with pytest.raises(DeviceError):
        st.configure_trigger(TriggerSettings(start_um=0.0, step_counts=1, num_pulses=1))
