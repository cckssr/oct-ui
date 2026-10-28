"""Camera control panel: exposure, gain, frame rate, ROI and live readouts."""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QGroupBox, QWidget

from oct_ui.core.models import CameraSettings
from oct_ui.infrastructure.config import AppConfig
from oct_ui.pyqt.camera_panel_ui import Ui_CameraPanel
from oct_ui.ui.i18n import apply_strings

_DEBOUNCE_MS = 300  # default of camera.edit_debounce_ms


class CameraPanel(QGroupBox):
    """View only: emits user intents, shows settings and statistics."""

    exposure_edited = Signal(float)
    gain_edited = Signal(float)
    frame_rate_edited = Signal(object)  # float, or None when frame-rate control is off
    auto_exposure_requested = Signal()
    roi_apply_requested = Signal()
    roi_reset_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ui = Ui_CameraPanel()
        self.ui.setupUi(self)
        self._config: AppConfig | None = None
        self._active = False
        self._locked = False
        self._timers: dict[str, QTimer] = {}
        for name, spin in (
            ("exposure", self.ui.spinExposure),
            ("gain", self.ui.spinGain),
            ("fps", self.ui.spinFrameRate),
        ):
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(_DEBOUNCE_MS)
            timer.timeout.connect(lambda n=name: self._emit(n))
            self._timers[name] = timer
            spin.valueChanged.connect(lambda _v, t=timer: t.start())
        self.ui.checkFrameRate.toggled.connect(self._on_frame_rate_toggled)
        self.ui.buttonAutoExposure.clicked.connect(self.auto_exposure_requested)
        self.ui.buttonRoiApply.clicked.connect(self.roi_apply_requested)
        self.ui.buttonRoiReset.clicked.connect(self.roi_reset_requested)
        self.ui.spinFrameRate.setEnabled(False)
        self.set_active(False)

    def apply_config(self, config: AppConfig) -> None:
        self._config = config
        apply_strings(self, config.section("ui").get("camera_panel", {}))
        cam = config.section("camera")
        for timer in self._timers.values():
            timer.setInterval(int(cam.get("edit_debounce_ms", _DEBOUNCE_MS)))
        self._show_unless_editing(
            "exposure", self.ui.spinExposure, cam.get("default_exposure_ms", 3.0)
        )
        self.ui.spinGain.setMaximum(cam.get("max_gain_db", 24.0))
        self.show_stats({})

    def _emit(self, name: str) -> None:
        if name == "exposure":
            self.exposure_edited.emit(self.ui.spinExposure.value())
        elif name == "gain":
            self.gain_edited.emit(self.ui.spinGain.value())
        elif self.ui.checkFrameRate.isChecked():
            self.frame_rate_edited.emit(self.ui.spinFrameRate.value())

    def scale_exposure(self, factor: float) -> None:
        """Multiply the exposure field by ``factor`` (keyboard shortcuts). Repeated calls add
        up in the field; the debounce timer sends only the final value to the camera."""
        spin = self.ui.spinExposure
        if not spin.isEnabled():
            return
        old = spin.value()
        new = round(old * factor, spin.decimals())
        if new == old:  # factor too small for the displayed precision: move one digit
            new = old + (1 if factor > 1 else -1) * 10.0 ** -spin.decimals()
        spin.setValue(new)

    def _on_frame_rate_toggled(self, on: bool) -> None:
        self.ui.spinFrameRate.setEnabled(on and self.ui.checkFrameRate.isEnabled())
        self.frame_rate_edited.emit(self.ui.spinFrameRate.value() if on else None)

    def set_locked(self, locked: bool) -> None:
        """Lock all controls while a scan owns the camera."""
        self._locked = locked
        self.set_active(self._active)

    def set_active(self, active: bool) -> None:
        """Enable or disable all controls (no camera connected); locked while scanning."""
        self._active = active
        active = active and not self._locked
        for w in (
            self.ui.spinExposure,
            self.ui.spinGain,
            self.ui.checkFrameRate,
            self.ui.buttonAutoExposure,
            self.ui.buttonRoiApply,
            self.ui.buttonRoiReset,
        ):
            w.setEnabled(active)
        self.ui.spinFrameRate.setEnabled(active and self.ui.checkFrameRate.isChecked())

    def _show_unless_editing(self, name: str, spin: QDoubleSpinBox, value: float) -> None:
        """Show a value reported by the camera, but never over an edit that is still waiting
        to be sent: the camera would otherwise overwrite the newer input with an older one."""
        if self._timers[name].isActive():
            return
        spin.blockSignals(True)
        spin.setValue(value)
        spin.blockSignals(False)

    def show_settings(self, s: CameraSettings) -> None:
        """Display actual settings (after snapping) without re-emitting edits."""
        self._show_unless_editing("exposure", self.ui.spinExposure, s.exposure_ms)
        self._show_unless_editing("gain", self.ui.spinGain, s.gain_db)
        self.ui.checkFrameRate.blockSignals(True)
        self.ui.checkFrameRate.setChecked(s.frame_rate_fps is not None)
        self.ui.checkFrameRate.blockSignals(False)
        if s.frame_rate_fps is not None:
            self._show_unless_editing("fps", self.ui.spinFrameRate, s.frame_rate_fps)
        self.ui.spinFrameRate.setEnabled(
            s.frame_rate_fps is not None and self.ui.checkFrameRate.isEnabled()
        )
        if s.roi is not None and self._config is not None:
            self.ui.valueRoi.setText(
                self._config.text(
                    "camera_panel.roi_format",
                    x0=s.roi.x0,
                    y0=s.roi.y0,
                    w=s.roi.width,
                    h=s.roi.height,
                )
            )

    def set_limits(self, limits: dict) -> None:
        """``exposure_range_ms`` (lo, hi) and ``max_fps`` as reported by the device."""
        if "exposure_range_ms" in limits:
            self.ui.spinExposure.blockSignals(True)
            self.ui.spinExposure.setRange(*limits["exposure_range_ms"])
            self.ui.spinExposure.blockSignals(False)
        if "max_fps" in limits:
            self.ui.spinFrameRate.setMaximum(max(limits["max_fps"], 0.1))

    def show_stats(self, stats: dict) -> None:
        cfg = self._config
        if cfg is None:
            return
        fps = stats.get("fps")
        self.ui.valueFps.setText(
            cfg.text("camera_panel.fps_format", v=fps) if fps is not None else "-"
        )
        gray = stats.get("max_gray")
        self.ui.valueMaxGray.setText(str(gray) if gray is not None else "-")
        sat = stats.get("saturated_pct")
        self.ui.valueSaturation.setText(
            cfg.text("camera_panel.percent_format", v=sat) if sat is not None else "-"
        )
        self.ui.valueMissed.setText(str(stats.get("frames_missed", "-")))
        self.ui.valueDropped.setText(str(stats.get("frames_dropped", "-")))
        warn = bool(sat and sat > 0.0)
        self.ui.valueSaturation.setStyleSheet("color: #d03030;" if warn else "")
