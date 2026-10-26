"""Connect / disconnect / reconnect and the simulation switch."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.devices.discovery import DeviceSet, create_devices
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.qt_threads import ConnectResult, ConnectWorker
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.stage_controller import StageController

_log = get_logger("connection")

DeviceFactory = Callable[[AppConfig, bool], DeviceSet]


class ConnectionController(QObject):
    """States: ``disconnected``, ``connecting``, ``connected`` (at least one device),
    ``error`` (nothing could be opened)."""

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
        self._factory = factory
        self._devices: DeviceSet | None = None
        self._worker: ConnectWorker | None = None
        self._state = "disconnected"
        self.simulate = False
        camera.failed.connect(self._on_camera_failed)
        stage.failed.connect(self._on_stage_failed)

    @property
    def state(self) -> str:
        return self._state

    @property
    def devices(self) -> DeviceSet | None:
        return self._devices

    def _set_state(self, state: str) -> None:
        self._state = state
        self.state_changed.emit(state)

    def _emit_device(self, device: str, led: str, key: str, **fmt: str) -> None:
        self.device_state_changed.emit(device, led, self._cfg.text(f"states.{key}", **fmt))

    # ---- actions -------------------------------------------------------------------------
    def connect_devices(self, simulate: bool | None = None) -> None:
        if self._state in ("connecting", "connected"):
            return
        if simulate is not None:
            self.simulate = simulate
        self._set_state("connecting")
        self._emit_device("camera", "busy", "connecting")
        self._emit_device("stage", "busy", "connecting")
        try:
            self._devices = self._factory(self._cfg, self.simulate)
        except Exception as exc:
            _log.exception("cannot create devices")
            self._on_connect_failed(str(exc))
            return
        self._worker = ConnectWorker(self._devices.camera, self._devices.stage, parent=self)
        self._worker.finished_connecting.connect(self._on_connected)
        self._worker.start()

    def disconnect_devices(self) -> None:
        if self._worker is not None:
            self._worker.wait(10_000)
            self._worker.deleteLater()
            self._worker = None
        self._camera.detach()
        self._stage.detach()
        if self._devices is not None:
            for dev in (self._devices.camera, self._devices.stage):
                try:
                    dev.close()
                except Exception as exc:
                    _log.warning("error while closing device: %s", exc)
            self._devices = None
        self._emit_device("camera", "off", "disconnected")
        self._emit_device("stage", "off", "disconnected")
        self._set_state("disconnected")

    def reconnect(self) -> None:
        self.disconnect_devices()
        self.connect_devices()

    # ---- worker results ------------------------------------------------------------------
    def _on_connected(self, result: ConnectResult) -> None:
        devices = self._devices
        if devices is None:  # disconnected while connecting
            return
        ok = 0
        if result.camera_error is None:
            self._camera.attach(devices.camera)
            info = devices.camera.info
            self._emit_device("camera", "ok", "connected_named", name=info.model)
            ok += 1
        else:
            self._emit_device("camera", "error", "error")
            self.message.emit(
                "error", self._cfg.message("camera_connect_failed", detail=result.camera_error)
            )
        if result.stage_error is None:
            self._stage.attach(devices.stage)
            self._emit_device("stage", "ok", "connected")
            ok += 1
        else:
            self._emit_device("stage", "error", "error")
            self.message.emit(
                "error", self._cfg.message("stage_connect_failed", detail=result.stage_error)
            )
        if ok:
            suffix = "_simulation" if devices.simulated else ""
            self.message.emit("info", self._cfg.message(f"connected{suffix}"))
        self._set_state("connected" if ok else "error")

    def _on_connect_failed(self, text: str) -> None:
        self._emit_device("camera", "error", "error")
        self._emit_device("stage", "error", "error")
        self.message.emit("error", self._cfg.message("connect_failed", detail=text))
        self._set_state("error")

    def _on_camera_failed(self, text: str) -> None:
        self._emit_device("camera", "error", "connection_lost")
        self.message.emit("error", self._cfg.message("camera_lost", detail=text))

    def _on_stage_failed(self, text: str) -> None:
        self._emit_device("stage", "error", "connection_lost")
        self.message.emit("error", self._cfg.message("stage_lost", detail=text))

    def shutdown(self) -> None:
        """Called on application exit."""
        if self._state != "disconnected":
            self.disconnect_devices()
