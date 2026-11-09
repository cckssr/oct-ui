"""The stop path: immediate, never behind queued commands, and the real adapter asks the
KDC101 for an abrupt (not profiled) stop."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest

from oct_ui.infrastructure.devices.base import DeviceError
from oct_ui.infrastructure.devices.kdc101_stage import Kdc101Stage
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.infrastructure.qt_threads import StageWorker


@pytest.fixture
def bench() -> SimulationBench:
    return SimulationBench(
        seed=3,
        stage_kwargs={"home_duration_s": 0.1, "accel_um_s2": 500.0},  # slow deceleration
        sample_latency_s=0.001,
    )


@pytest.fixture
def stage(bench):
    st = bench.make_stage()
    st.open()
    yield st
    st.close()


@pytest.fixture
def worker(qtbot, stage):
    w = StageWorker(stage, poll_idle_s=0.02, poll_moving_s=0.01)
    w.start()
    w.home().result(timeout=2)
    qtbot.waitUntil(lambda: w.last_status is not None and w.last_status.is_homed, timeout=3000)
    w.set_velocity(2000.0).result(timeout=2)
    yield w
    w.abort()
    assert w.wait(3000)


def test_mock_stop_is_immediate_not_a_deceleration_ramp(stage):
    stage.home()
    stage.wait_until_stopped(2.0)
    stage.set_velocity(1000.0)
    stage.move_to(5000.0)
    time.sleep(0.3)
    assert stage.status().is_moving
    stage.stop()
    assert not stage.status().is_moving  # at 500 um/s^2 a profiled stop would take 2 s
    p = stage.status().position_um
    time.sleep(0.1)
    assert stage.status().position_um == p


def test_worker_stop_latency_is_far_below_100_ms(qtbot, worker, stage):
    worker.move_to(5000.0).result(timeout=2)
    qtbot.waitUntil(lambda: stage.status().is_moving, timeout=2000)
    time.sleep(0.2)
    t0 = time.perf_counter()
    worker.stop().result(timeout=1)
    latency = time.perf_counter() - t0
    assert not stage._kin.is_moving()
    assert latency < 0.1


def test_stop_does_not_wait_behind_a_busy_command_queue(qtbot, worker, stage):
    """A long command on the worker thread (here 1 s) must not delay the stop."""
    worker.move_to(5000.0).result(timeout=2)
    qtbot.waitUntil(lambda: stage.status().is_moving, timeout=2000)
    started = threading.Event()

    def slow(_st) -> None:
        started.set()
        time.sleep(1.0)

    worker.run_in_thread(slow)  # occupies the worker thread
    assert started.wait(2.0)
    t0 = time.perf_counter()
    worker.stop().result(timeout=1)
    assert time.perf_counter() - t0 < 0.1
    assert not stage._kin.is_moving()


def test_motion_commands_queued_before_a_stop_are_dropped(qtbot, worker, stage):
    """Press + release of the jog key faster than the worker thread: the stop must win."""
    started = threading.Event()

    def slow(_st) -> None:
        started.set()
        time.sleep(0.4)

    worker.run_in_thread(slow)
    assert started.wait(2.0)
    p0 = stage.status().position_um
    worker.jog(+1)  # queued behind the slow command
    worker.move_to(p0 + 1000.0)
    worker.stop()
    qtbot.wait(900)  # the slow command is done, the queue was processed
    assert not stage._kin.is_moving()
    assert stage.status().position_um == p0
    worker.move_to(p0 + 100.0).result(timeout=2)  # later commands work again
    qtbot.waitUntil(lambda: stage._kin.is_moving() or stage.status().position_um > p0, timeout=2000)


def test_stop_failure_is_reported(qtbot, worker, stage):
    stage.close()
    with qtbot.waitSignal(worker.command_failed, timeout=2000):
        future = worker.stop()
    with pytest.raises(Exception, match="not open"):
        future.result(timeout=1)


# ---- the real adapter (fake motor) ---------------------------------------------------------
class _FakeMotor:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def stop(self, **kwargs):
        self.calls.append(("stop", kwargs))

    def get_status(self):
        self.calls.append(("get_status",))
        return ["homed"]

    def get_position(self):
        self.calls.append(("get_position",))
        return 0.001

    def get_velocity_parameters(self):
        self.calls.append(("get_velocity_parameters",))
        return SimpleNamespace(max_velocity=0.001)

    def setup_velocity(self, **kwargs):
        self.calls.append(("setup_velocity", kwargs))
        return SimpleNamespace(max_velocity=kwargs["max_velocity"])


def _adapter() -> tuple[Kdc101Stage, _FakeMotor]:
    st = Kdc101Stage()
    motor = _FakeMotor()
    st._motor = motor
    return st, motor


def test_kdc101_stop_is_the_immediate_stop_and_does_not_wait():
    st, motor = _adapter()
    st.stop()
    assert motor.calls == [("stop", {"immediate": True, "sync": False})]


def test_kdc101_status_reads_the_velocity_only_once():
    st, motor = _adapter()
    for _ in range(3):
        status = st.status()
    assert status.velocity_um_s == pytest.approx(1000.0) and status.is_homed
    assert sum(c[0] == "get_velocity_parameters" for c in motor.calls) == 1
    st.set_velocity(500.0)  # a new velocity updates the cache without another read
    assert st.status().velocity_um_s == pytest.approx(500.0)
    assert sum(c[0] == "get_velocity_parameters" for c in motor.calls) == 1


def test_kdc101_stop_is_not_blocked_by_a_status_poll_in_progress():
    """The adapter lock is only held for single device calls."""
    st, motor = _adapter()
    gate = threading.Event()
    original = motor.get_position

    def slow_position():
        gate.wait(0.05)
        return original()

    motor.get_position = slow_position
    poller = threading.Thread(target=lambda: [st.status() for _ in range(3)])
    poller.start()
    t0 = time.perf_counter()
    st.stop()
    assert time.perf_counter() - t0 < 0.2  # at most the one call in progress
    poller.join()


# ---- unsolicited controller messages (stage moved with the KDC's own buttons) --------------
class _DesyncedMotor(_FakeMotor):
    """The first query hits a stale unsolicited message; the input buffer must be drained."""

    def __init__(self) -> None:
        super().__init__()
        self.stale = True

    def flush_comm(self):
        self.calls.append(("flush_comm",))
        self.stale = False

    def get_position(self):
        if self.stale:
            raise RuntimeError("unexpected command received: expected 0x0412, got 0x0464")
        return super().get_position()


def test_kdc101_recovers_from_an_unexpected_controller_message():
    st = Kdc101Stage()
    motor = _DesyncedMotor()
    st._motor = motor
    status = st.status()  # would raise without the flush and the repeat
    assert status.position_um == pytest.approx(1000.0)
    assert ("flush_comm",) in motor.calls


def test_kdc101_reports_the_error_when_the_link_stays_broken():
    st = Kdc101Stage()
    motor = _DesyncedMotor()
    motor.flush_comm = lambda: (_ for _ in ()).throw(OSError("device gone"))
    st._motor = motor
    with pytest.raises(DeviceError, match="get_position failed"):
        st.status()


def test_stage_worker_survives_isolated_status_poll_failures(qtbot, stage, monkeypatch):
    real_status = stage.status
    fail = {"left": 2}

    def flaky():
        if fail["left"] > 0:
            fail["left"] -= 1
            raise DeviceError("transient")
        return real_status()

    monkeypatch.setattr(stage, "status", flaky)
    w = StageWorker(stage, poll_idle_s=0.01, poll_moving_s=0.01)
    statuses, failures = [], []
    w.status_updated.connect(statuses.append)
    w.failed.connect(failures.append)
    w.start()
    qtbot.waitUntil(lambda: len(statuses) >= 3, timeout=2000)
    assert failures == []
    w.abort()
    assert w.wait(3000)


def test_stage_worker_gives_up_after_repeated_status_poll_failures(qtbot, stage, monkeypatch):
    def broken():
        raise DeviceError("connection lost")

    monkeypatch.setattr(stage, "status", broken)
    w = StageWorker(stage, poll_idle_s=0.01)
    with qtbot.waitSignal(w.failed, timeout=2000) as blocker:
        w.start()
    assert "connection lost" in blocker.args[0]
    assert w.wait(3000)


def test_kdc101_retries_while_the_controller_keeps_sending_unsolicited_messages():
    class _Chatty(_FakeMotor):
        def __init__(self) -> None:
            super().__init__()
            self.fail_left = 2

        def get_status(self):
            if self.fail_left > 0:
                self.fail_left -= 1
                raise RuntimeError("unexpected command received: expected 0x042a, got 0x0522")
            return super().get_status()

        def flush_comm(self):
            self.calls.append(("flush_comm",))

    st = Kdc101Stage()
    st._motor = motor = _Chatty()
    assert st.status().is_homed
    assert sum(c == ("flush_comm",) for c in motor.calls) == 2


def test_lost_stage_is_logged_without_a_traceback(qtbot, stage, monkeypatch, caplog):
    def unplugged():
        raise DeviceError("KDC101 get_status failed: UsbError: [Errno 19] No such device")

    monkeypatch.setattr(stage, "status", unplugged)
    w = StageWorker(stage, poll_idle_s=0.01)
    with qtbot.waitSignal(w.failed, timeout=2000):
        w.start()
    assert w.wait(3000)
    records = [r for r in caplog.records if "stage worker failed" in r.getMessage()]
    assert len(records) == 1 and not records[0].exc_info
    assert "No such device" in records[0].getMessage()
