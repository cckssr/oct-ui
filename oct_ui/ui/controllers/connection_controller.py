"""Connect / disconnect / reconnect of each device and the simulation switch."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from PySide6.QtCore import QObject, Signal

from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.discovery import DeviceSet, create_devices
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import ConnectResult, ConnectWorker
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.stage_controller import StageController

_log = get_logger("connection")

DeviceFactory = Callable[[AppConfig, bool], DeviceSet]

DEVICES = ("camera", "stage")
# per-device connection state -> LED state of the status panel
_LEDS = {"disconnected": "off", "connecting": "busy", "connected": "ok", "error": "error"}


class ConnectionController(QObject):
    """Each device (``camera``, ``stage``) is ``disconnected``, ``connecting``, ``connected``
    or ``error`` on its own. ``state`` summarises them: ``connecting`` (any device is),
    ``connected`` (at least one device), ``error`` (none connected, one failed), else
    ``disconnected``."""

    state_changed = Signal(str)
    # device ("camera"/"stage"), LED state ("off"/"ok"/"busy"/"error"), text
    device_state_changed = Signal(str, str, str)
    message = Signal(str, str)  # level, text

    def __init__(
        self,
        config: AppConfig,
        camera: CameraController,
        stage: StageController,
        factory: DeviceFactory = create_devices,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = config
        self._camera = camera
        self._stage = stage
        self._controllers = {"camera": camera, "stage": stage}
        self._factory = factory
        self._devices: DeviceSet | None = None
        self._workers: list[ConnectWorker] = []
        self._device_states = dict.fromkeys(DEVICES, "disconnected")
        self._state = "disconnected"
        self.simulate = False
        camera.failed.connect(self._on_camera_failed)
        stage.failed.connect(self._on_stage_failed)

    @property
    def state(self) -> str:
        return self._state

    @property
    def device_states(self) -> dict[str, str]:
        """Connection state of ``camera`` and ``stage``."""
        return dict(self._device_states)

    @property
    def devices(self) -> DeviceSet | None:
        """The device objects while any device is in use (a device may not be open)."""
        return self._devices

    def _summary(self) -> str:
        states = self._device_states.values()
        for state in ("connecting", "connected", "error"):
            if state in states:
                return state
        return "disconnected"

    def _update_state(self) -> None:
        self._state = self._summary()
        self.state_changed.emit(self._state)

    def _set_device(
        self, device: str, state: str, key: str, update: bool = True, **fmt: str
    ) -> None:
        """Record the state of one device and show it (``key`` is a ``states.*`` text)."""
        self._device_states[device] = state
        self.device_state_changed.emit(device, _LEDS[state], self._cfg.text(f"states.{key}", **fmt))
        if update:
            self._update_state()

    def _prune_workers(self) -> None:
        for worker in [w for w in self._workers if w.isFinished()]:
            self._workers.remove(worker)
            worker.deleteLater()

    # ---- actions -------------------------------------------------------------------------
    def connect_devices(self, simulate: bool | None = None) -> None:
        """Connect every device that is not connected yet."""
        if simulate is not None:
            self.simulate = simulate
        self._connect(DEVICES)

    def connect_device(self, device: str) -> None:
        """Connect one device (also retries a failed one or re-opens a lost connection)."""
        self._connect((device,))

    def _connect(self, devices: Iterable[str]) -> None:
        names = [d for d in devices if self._device_states[d] in ("disconnected", "error")]
        if not names:
            return
        self._prune_workers()
        for name in names:
            self._release(name)  # a lost connection may still hold the device
            self._set_device(name, "connecting", "connecting", update=False)
        self._update_state()
        if self._devices is None:
            try:
                self._devices = self._factory(self._cfg, self.simulate)
            except Exception as exc:
                _log.exception("cannot create devices")
                self._on_connect_failed(names, str(exc))
                return
        worker = ConnectWorker(
            self._devices.camera if "camera" in names else None,
            self._devices.stage if "stage" in names else None,
            parent=self,
        )
        worker.finished_connecting.connect(self._on_connected)
        self._workers.append(worker)
        worker.start()

    def disconnect_device(self, device: str) -> None:
        if self._device_states[device] == "connecting":
            return
        self._release(device)
        self._set_device(device, "disconnected", "disconnected")
        if not any(s in ("connecting", "connected") for s in self._device_states.values()):
            self._drop_devices()

    def disconnect_devices(self) -> None:
        for worker in self._workers:
            worker.wait(10_000)
            worker.finished_connecting.disconnect(self._on_connected)  # no late result
            worker.deleteLater()
        self._workers.clear()
        for name in DEVICES:
            self._release(name)
            self._set_device(name, "disconnected", "disconnected", update=False)
        self._drop_devices()
        self._update_state()

    def reconnect(self) -> None:
        self.disconnect_devices()
        self.connect_devices()

    def _release(self, device: str) -> None:
        """Stop the controller of one device and close the device (safe to repeat)."""
        self._controllers[device].detach()
        if self._devices is not None:
            try:
                getattr(self._devices, device).close()
            except Exception as exc:
                _log.warning("error while closing %s: %s", device, exc)

    def _drop_devices(self) -> None:
        """Forget the device objects (closing what is still open, e.g. after a lost link)."""
        if self._devices is not None:
            for name in DEVICES:
                self._release(name)
            self._devices = None

    # ---- worker results ------------------------------------------------------------------
    def _on_connected(self, result: ConnectResult) -> None:
        devices = self._devices
        if devices is None:  # disconnected while connecting
            return
        self._prune_workers()
        connected = 0
        for name in result.attempted:
            if self._device_states[name] != "connecting":
                continue
            error = getattr(result, f"{name}_error")
            if error is not None:
                self._set_device(name, "error", "error", update=False)
                self.message.emit(
                    "error", self._cfg.message(f"{name}_connect_failed", detail=error)
                )
                continue
            connected += 1
            if name == "camera":
                self._camera.attach(devices.camera)
                model = devices.camera.info.model
                self._set_device(name, "connected", "connected_named", update=False, name=model)
            else:
                self._stage.attach(devices.stage)
                model = devices.stage.model
                self._set_device(
                    name,
                    "connected",
                    "connected_named" if model else "connected",
                    update=False,
                    name=model or "",
                )
        if connected:
            suffix = "_simulation" if devices.simulated else ""
            self.message.emit("info", self._cfg.message(f"connected{suffix}"))
        self._update_state()

    def _on_connect_failed(self, names: Iterable[str], text: str) -> None:
        for name in names:
            self._set_device(name, "error", "error", update=False)
        self.message.emit("error", self._cfg.message("connect_failed", detail=text))
        self._update_state()

    def _on_camera_failed(self, text: str) -> None:
        self._set_device("camera", "error", "connection_lost")
        self.message.emit("error", self._cfg.message("camera_lost", detail=text))

    def _on_stage_failed(self, text: str) -> None:
        self._set_device("stage", "error", "connection_lost")
        self.message.emit("error", self._cfg.message("stage_lost", detail=text))

    def shutdown(self) -> None:
        """Called on application exit."""
        if self._state != "disconnected":
            self.disconnect_devices()
