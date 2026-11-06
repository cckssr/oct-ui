"""Device status panel: LED, state text and a connect / disconnect button per device."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGroupBox, QPushButton, QWidget

from oct_ui.infrastructure.config import AppConfig
from oct_ui.pyqt.devices_panel_ui import Ui_DevicesPanel
from oct_ui.ui.i18n import apply_strings


class DevicesPanel(QGroupBox):
    connect_requested = Signal(str)  # device ("camera" / "stage")
    disconnect_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ui = Ui_DevicesPanel()
        self.ui.setupUi(self)
        self._config: AppConfig | None = None
        self._leds = {"camera": "off", "stage": "off"}
        self._locked = False
        for device in self._leds:
            self._button(device).clicked.connect(lambda _checked=False, d=device: self._on_click(d))

    def apply_config(self, config: AppConfig) -> None:
        self._config = config
        apply_strings(self, config.section("ui").get("devices_panel", {}))
        self.set_device_state("camera", "off", config.text("states.disconnected"))
        self.set_device_state("stage", "off", config.text("states.disconnected"))

    def _button(self, device: str) -> QPushButton:
        return self.ui.buttonCameraConnect if device == "camera" else self.ui.buttonStageConnect

    def set_device_state(self, device: str, led: str, text: str) -> None:
        """``device`` is ``"camera"`` or ``"stage"``; ``led`` one of the StatusLed states."""
        led_widget = self.ui.ledCamera if device == "camera" else self.ui.ledStage
        label = self.ui.valueCameraState if device == "camera" else self.ui.valueStageState
        led_widget.set_state(led)
        label.setText(text)
        self._leds[device] = led
        self._update_button(device)

    def set_locked(self, locked: bool) -> None:
        """No (dis)connecting while a scan uses the devices."""
        self._locked = locked
        for device in self._leds:
            self._update_button(device)

    def _update_button(self, device: str) -> None:
        button, led = self._button(device), self._leds[device]
        if self._config is not None:
            key = "text_disconnect" if led == "ok" else "text_connect"
            button.setText(self._config.text(f"devices_panel.{key}"))
        button.setEnabled(led != "busy" and not self._locked)

    def _on_click(self, device: str) -> None:
        if self._leds[device] == "ok":
            self.disconnect_requested.emit(device)
        else:  # off, or error (connect again, also after a lost connection)
            self.connect_requested.emit(device)
