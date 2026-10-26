"""Device status panel (LEDs for camera and stage)."""

from __future__ import annotations

from PySide6.QtWidgets import QGroupBox, QWidget

from oct_ui.infrastructure.config import AppConfig
from oct_ui.pyqt.devices_panel_ui import Ui_DevicesPanel
from oct_ui.ui.i18n import apply_strings


class DevicesPanel(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ui = Ui_DevicesPanel()
        self.ui.setupUi(self)

    def apply_config(self, config: AppConfig) -> None:
        apply_strings(self, config.section("ui").get("devices_panel", {}))
        self.set_device_state("camera", "off", config.text("states.disconnected"))
        self.set_device_state("stage", "off", config.text("states.disconnected"))

    def set_device_state(self, device: str, led: str, text: str) -> None:
        """``device`` is ``"camera"`` or ``"stage"``; ``led`` one of the StatusLed states."""
        led_widget = self.ui.ledCamera if device == "camera" else self.ui.ledStage
        label = self.ui.valueCameraState if device == "camera" else self.ui.valueStageState
        led_widget.set_state(led)
        label.setText(text)
