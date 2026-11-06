"""Mock stage implementing :class:`StageDevice` on top of the simulation bench."""

from __future__ import annotations

import random
import time
from typing import TYPE_CHECKING

from oct_ui.core.models import StageSample, StageStatus, TriggerSettings
from oct_ui.infrastructure.devices.base import DeviceError

if TYPE_CHECKING:
    from oct_ui.infrastructure.mocks.bench import SimulationBench


class MockStage:
    def __init__(self, bench: SimulationBench) -> None:
        self._bench = bench
        self._kin = bench.kinematics
        self._open = False

    @property
    def serial(self) -> str:
        return "SIM-KDC101"

    @property
    def model(self) -> str | None:
        return "MTS25/M-Z8"

    @property
    def is_open(self) -> bool:
        return self._open

    def open(self) -> None:
        self._open = True

    def close(self) -> None:
        self._open = False

    def _require_open(self) -> None:
        if not self._open:
            raise DeviceError("stage is not open")

    def home(self) -> None:
        self._require_open()
        self._kin.home()

    def move_to(self, position_um: float) -> None:
        self._require_open()
        try:
            self._kin.move_to(position_um)
        except (ValueError, RuntimeError) as exc:
            raise DeviceError(str(exc)) from exc

    def move_by(self, distance_um: float) -> None:
        self._require_open()
        try:
            self._kin.move_by(distance_um)
        except (ValueError, RuntimeError) as exc:
            raise DeviceError(str(exc)) from exc

    def jog(self, direction: int) -> None:
        self._require_open()
        try:
            self._kin.jog(1 if direction > 0 else -1)
        except RuntimeError as exc:
            raise DeviceError(str(exc)) from exc

    def stop(self) -> None:
        """Abrupt stop, like the real adapter (no deceleration ramp)."""
        self._require_open()
        self._kin.stop(immediate=True)

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> None:
        self._require_open()
        self._kin.set_velocity(velocity_um_s, accel_um_s2)

    def status(self) -> StageStatus:
        self._require_open()
        k = self._kin
        return StageStatus(
            position_um=k.encoder_position_um(),
            is_moving=k.is_moving(),
            is_homed=k.is_homed(),
            is_homing=k.is_homing(),
            velocity_um_s=k.velocity_um_s,
            min_um=k.min_um,
            max_um=k.max_um,
        )

    def sample(self) -> StageSample:
        """Position read with simulated round-trip latency; value taken at the midpoint."""
        self._require_open()
        rtt = self._bench.sample_latency_s
        t_req_ns = time.perf_counter_ns()
        if rtt > 0:
            time.sleep(rtt * random.uniform(0.7, 1.3))
        t_rep_ns = time.perf_counter_ns()
        pos = self._kin.encoder_position_um(0.5 * (t_req_ns + t_rep_ns) * 1e-9)
        return StageSample(t_req_ns, t_rep_ns, pos)

    def configure_trigger(self, settings: TriggerSettings | None) -> None:
        self._require_open()
        self._bench.trigger.configure(settings)

    def wait_until_stopped(self, timeout_s: float = 60.0) -> bool:
        deadline = time.perf_counter() + timeout_s
        while self._kin.is_moving() or self._kin.is_homing():
            if time.perf_counter() > deadline:
                return False
            time.sleep(0.005)
        return True
