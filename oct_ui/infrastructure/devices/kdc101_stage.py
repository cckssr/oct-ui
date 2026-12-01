"""Real stage adapter: MTS25-Z8 on a KDC101 via pylablib (imported lazily).

pylablib reports positions in metres with ``scale="MTS25-Z8"``; this adapter converts to um.
Every call into the motor is serialised with a lock.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

from oct_ui.core.models import StageSample, StageStatus, TriggerSettings
from oct_ui.infrastructure.devices import kinesis_link
from oct_ui.infrastructure.devices.base import DeviceError, DeviceNotAvailableError
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("stage")
_M_TO_UM = 1e6
_STAGE_SCALE = "MTS25-Z8"
_LIMIT_MARGIN_UM = 1.0
_CALL_ATTEMPTS = 3  # tries per motor call when unsolicited controller messages get in the way


@dataclass(frozen=True)
class StageModel:
    """A stage type the KDC101 can drive with the same encoder scale (34 304 counts/mm)."""

    label: str  # product name shown to the user
    travel_um: float


# Keyed by the stage name pylablib reports for the stage ID stored in the controller.
STAGE_MODELS: dict[str, StageModel] = {
    "MTS25-Z8": StageModel("MTS25/M-Z8", 25_000.0),
    "MTS50-Z8": StageModel("MTS50/M-Z8", 50_000.0),
}


def _import_thorlabs() -> Any:
    try:
        from pylablib.devices import Thorlabs
    except ImportError as exc:
        raise DeviceNotAvailableError(f"pylablib is not available: {exc}") from exc
    return Thorlabs


class Kdc101Stage:
    """Implements :class:`oct_ui.infrastructure.devices.base.StageDevice`."""

    def __init__(
        self,
        serial: str | None = None,
        min_um: float = 0.0,
        max_um: float = 25_000.0,
        default_velocity_um_s: float = 1000.0,
        backend: str = "auto",
        model: str | None = None,
    ) -> None:
        """``model``: key of :data:`STAGE_MODELS` that replaces the detection from the stage ID
        stored in the controller (for controllers that do not know their stage); ``min_um`` /
        ``max_um`` apply as long as the model is unknown."""
        self._serial = serial
        self._backend = backend
        self._model_override = model if model in STAGE_MODELS else None
        if model not in (None, "auto") and self._model_override is None:
            _log.warning("unknown stage model %r, detecting it from the controller", model)
        self._model: StageModel | None = None
        self._min_um = min_um
        self._max_um = self._default_max_um = max_um
        self._default_velocity_um_s = default_velocity_um_s
        self._motor: Any = None
        self._velocity_um_s: float | None = None  # cached: saves one USB round trip per poll
        self._lock = threading.RLock()

    @property
    def serial(self) -> str | None:
        """Serial number of the connected controller (known after ``open``)."""
        return self._serial

    @property
    def model(self) -> str | None:
        """Product name of the connected stage (e.g. ``"MTS50/M-Z8"``), None if not recognised."""
        return None if self._model is None else self._model.label

    @property
    def is_open(self) -> bool:
        return self._motor is not None

    def _detect_model(self, motor: Any) -> StageModel | None:
        """Stage type from the override or from the stage ID the controller stores (set by
        Kinesis). Uses pylablib's autodetection, which has no public accessor."""
        name = self._model_override
        if name is None:
            try:
                name = motor._autodetect_stage()
            except Exception as exc:
                _log.warning("cannot read the stage type from the KDC101: %s", exc)
                return None
        model = STAGE_MODELS.get(name or "")
        if model is None:
            _log.warning(
                "stage type %r not recognised: using the configured travel; "
                "set stage.model in config.json to choose it",
                name,
            )
        return model

    def open(self) -> None:
        thorlabs = _import_thorlabs()
        try:
            ports = kinesis_link.list_ports(self._backend)
            if self._serial is not None:
                ports = [p for p in ports if p.serial == self._serial]
            if not ports:
                raise DeviceNotAvailableError(f"no KDC101 found (serial={self._serial})")
            port = ports[0]
            conn = kinesis_link.connection_for(port, self._backend)
            motor = thorlabs.KinesisMotor(conn, scale=_STAGE_SCALE)
            motor.flush_comm()
            self._model = self._detect_model(motor)
            self._max_um = self._default_max_um if self._model is None else self._model.travel_um
            self._motor = motor
            self._serial = serial = port.serial
            self.set_velocity(self._default_velocity_um_s)
        except DeviceError:
            raise
        except Exception as exc:
            self._motor = None
            raise DeviceError(f"cannot open KDC101: {exc}") from exc
        _log.info(
            "KDC101 opened (%s, stage %s, travel to %.0f um)", serial, self.model, self._max_um
        )

    def close(self) -> None:
        with self._lock:
            motor, self._motor = self._motor, None
        if motor is not None:
            try:
                motor.close()
            except Exception as exc:
                _log.warning("error while closing KDC101: %s", exc)

    def _m(self) -> Any:
        if self._motor is None:
            raise DeviceError("stage is not open")
        return self._motor

    def _call(self, fn: str, *args: Any, **kwargs: Any) -> Any:
        """Run one motor call under the lock.

        The KDC101 also sends unsolicited messages (move completed / stopped, status updates),
        e.g. after the stage was moved with the controller's own buttons. pylablib raises on a
        reply it did not expect and leaves the real reply in the input buffer, so every later
        query would read the previous one's reply. After a failure the buffer is therefore
        drained and the call is repeated (up to ``_CALL_ATTEMPTS`` tries).
        """
        with self._lock:
            motor = self._m()
            for attempt in range(1, _CALL_ATTEMPTS + 1):
                try:
                    return getattr(motor, fn)(*args, **kwargs)
                except Exception as exc:
                    if attempt == _CALL_ATTEMPTS or not self._resync(motor):
                        raise DeviceError(f"KDC101 {fn} failed: {exc}") from exc
                    _log.warning("KDC101 %s failed (%s); input buffer flushed, retrying", fn, exc)
            raise AssertionError("unreachable")

    @staticmethod
    def _resync(motor: Any) -> bool:
        """Drop all pending bytes from the controller; False if the link itself is broken."""
        try:
            motor.flush_comm()
        except Exception as exc:
            _log.warning("KDC101 input buffer could not be flushed: %s", exc)
            return False
        return True

    # ---- motion -----------------------------------------------------------------------
    def home(self) -> None:
        self._call("home", sync=False, force=True)

    def _check(self, position_um: float) -> float:
        if not (self._min_um - 1e-6 <= position_um <= self._max_um + 1e-6):
            raise DeviceError(
                f"target {position_um:.1f} um outside [{self._min_um}, {self._max_um}]"
            )
        return position_um

    def move_to(self, position_um: float) -> None:
        self._call("move_to", self._check(position_um) / _M_TO_UM)

    def move_by(self, distance_um: float) -> None:
        with self._lock:
            target = self._call("get_position") * _M_TO_UM + distance_um
            self.move_to(target)

    def jog(self, direction: int) -> None:
        # explicit move to the end of travel: independent of pylablib's jog sign convention
        if direction > 0:
            self.move_to(self._max_um - _LIMIT_MARGIN_UM)
        else:
            self.move_to(self._min_um + _LIMIT_MARGIN_UM)

    def stop(self) -> None:
        """Abrupt stop (``immediate=True``: no deceleration ramp), without waiting for rest.

        Only takes the adapter lock for the single write: no other method holds it across a
        blocking wait, so a stop never queues behind a long operation."""
        self._call("stop", immediate=True, sync=False)

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> None:
        params = self._call(
            "setup_velocity",
            max_velocity=velocity_um_s / _M_TO_UM,
            acceleration=None if accel_um_s2 is None else accel_um_s2 / _M_TO_UM,
        )
        self._velocity_um_s = float(params.max_velocity) * _M_TO_UM

    def status(self) -> StageStatus:
        # Every device call takes the lock on its own (no lock across the whole poll), so a
        # concurrent stop waits for one USB transaction at most.
        flags = self._call("get_status")
        position_um = self._call("get_position") * _M_TO_UM
        if self._velocity_um_s is None:
            self._velocity_um_s = self._call("get_velocity_parameters").max_velocity * _M_TO_UM
        velocity = self._velocity_um_s
        moving_flags = ("moving_fw", "moving_bk", "jogging_fw", "jogging_bk", "active")
        return StageStatus(
            position_um=position_um,
            is_moving=any(f in flags for f in moving_flags),
            is_homed="homed" in flags,
            is_homing="homing" in flags,
            velocity_um_s=velocity,
            min_um=self._min_um,
            max_um=self._max_um,
        )

    def sample(self) -> StageSample:
        with self._lock:
            t_req = time.perf_counter_ns()
            position = self._call("get_position")
            t_rep = time.perf_counter_ns()
        return StageSample(t_req, t_rep, position * _M_TO_UM)

    def configure_trigger(self, settings: TriggerSettings | None) -> None:
        """TRIG1 as position-step pulse output (``out_pulse_fw`` / ``out_pulse_bk``).

        The order matters (measured on a KDC101, fw 2.2.6): writing the position parameters
        after the pulse mode switches the pulse output off again, so they go first and the
        mode last. ``ncycles`` must be at least 1, with 0 the controller sends no pulse.
        """
        if settings is None:
            self._call("setup_kcube_trigio", trig1_mode="off")
            return
        width_s = settings.pulse_width_us * 1e-6
        start_m = settings.start_um / _M_TO_UM
        step_m = settings.step_nm * 1e-9
        with self._lock:
            if settings.forward:
                self._call(
                    "setup_kcube_trigpos",
                    start_fw=start_m,
                    step_fw=step_m,
                    num_fw=settings.num_pulses,
                    width=width_s,
                    ncycles=1,
                )
                self._call("setup_kcube_trigio", trig1_mode="out_pulse_fw", trig1_pol=True)
            else:
                self._call(
                    "setup_kcube_trigpos",
                    start_bk=start_m,
                    step_bk=step_m,
                    num_bk=settings.num_pulses,
                    width=width_s,
                    ncycles=1,
                )
                self._call("setup_kcube_trigio", trig1_mode="out_pulse_bk", trig1_pol=True)

    def wait_until_stopped(self, timeout_s: float = 60.0) -> bool:
        deadline = time.perf_counter() + timeout_s
        while True:
            s = self.status()
            if not (s.is_moving or s.is_homing):
                return True
            if time.perf_counter() > deadline:
                return False
            time.sleep(0.05)
