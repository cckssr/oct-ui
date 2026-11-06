"""Scan setup panel: mode, range, sampling, correlation method, plan summary, start/abort."""

from __future__ import annotations

import html
from dataclasses import dataclass

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QComboBox, QGroupBox, QWidget

from oct_ui.core.models import (
    CorrelationMethod,
    EnvelopeMethod,
    ScanDirection,
    ScanMode,
    ScanPlan,
    ScanSource,
    StripOrientation,
)
from oct_ui.infrastructure.config import AppConfig
from oct_ui.pyqt.scan_panel_ui import Ui_ScanPanel
from oct_ui.ui.i18n import apply_strings

_EXPOSURE_DEBOUNCE_MS = 300  # default of camera.edit_debounce_ms
_COLORS = {"error": "#d03030", "warning": "#c08000", "info": ""}


@dataclass(frozen=True)
class ScanInputs:
    """Everything the user can edit in the panel (``end_um`` already resolved from a depth).

    ``start_um`` is where the sweep begins and ``end_um`` where it finishes; the sweep runs
    backward if ``end_um < start_um`` (see ``ScanSettings.bounds_for_sweep``)."""

    mode: ScanMode
    method: CorrelationMethod
    start_um: float
    end_um: float
    step_nm: float
    exposure_ms: float
    wavelength_nm: float
    prerun_um: float
    save_raw: bool
    envelope: EnvelopeMethod
    source: ScanSource = ScanSource.DEFAULT


class ScanPanel(QGroupBox):
    """View only: emits user intents and shows the plan summary, messages and progress."""

    inputs_changed = Signal()
    exposure_edited = Signal(float)  # debounced: the camera follows this field
    start_requested = Signal()
    abort_requested = Signal()
    take_position_requested = Signal()
    trigger_test_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ui = Ui_ScanPanel()
        self.ui.setupUi(self)
        self._config: AppConfig | None = None
        self._busy = False
        self._start_enabled = False
        self._test_enabled = False
        self._key_hint = ""
        self._start_reason = ""
        ui = self.ui
        self._exposure_timer = QTimer(self)
        self._exposure_timer.setSingleShot(True)
        self._exposure_timer.setInterval(_EXPOSURE_DEBOUNCE_MS)
        self._exposure_timer.timeout.connect(
            lambda: self.exposure_edited.emit(self.ui.spinExposure.value())
        )
        for combo in (
            ui.comboMode,
            ui.comboMethod,
            ui.comboEndMode,
            ui.comboEnvelope,
            ui.comboSource,
        ):
            combo.currentIndexChanged.connect(self._on_edited)
        ui.comboMode.currentIndexChanged.connect(self._refill_source)
        for spin in (
            ui.spinStart,
            ui.spinEnd,
            ui.spinStep,
            ui.spinExposure,
            ui.spinWavelength,
            ui.spinPrerun,
        ):
            spin.valueChanged.connect(self._on_edited)
        ui.spinExposure.valueChanged.connect(lambda _v: self._exposure_timer.start())
        ui.checkSaveRaw.toggled.connect(self._on_edited)
        ui.comboEndMode.currentIndexChanged.connect(self._on_end_mode_changed)
        ui.buttonStart.clicked.connect(self.start_requested)
        ui.buttonAbort.clicked.connect(self.abort_requested)
        ui.buttonStartFromStage.clicked.connect(self.take_position_requested)
        ui.buttonTriggerTest.clicked.connect(self.trigger_test_requested)
        self._end_mode = "end"
        self._travel = (0.0, 25_000.0)
        self.set_busy(False)

    # ---- configuration -------------------------------------------------------------------
    @staticmethod
    def _fill(combo: QComboBox, items: dict[str, str]) -> None:
        combo.blockSignals(True)
        combo.clear()
        for key, text in items.items():
            combo.addItem(text, key)
        combo.blockSignals(False)

    def set_travel_range(self, min_um: float, max_um: float) -> None:
        """Limits of the connected stage for the start and end position."""
        self._travel = (min_um, max_um)
        self.ui.spinStart.blockSignals(True)
        self.ui.spinStart.setRange(min_um, max_um)
        self.ui.spinStart.blockSignals(False)
        self._update_end_range()

    def _update_end_range(self) -> None:
        """The end field holds a position, or a signed depth relative to the start."""
        lo, hi = self._travel
        limit = (-(hi - lo), hi - lo) if self._end_mode == "depth" else (lo, hi)
        self.ui.spinEnd.blockSignals(True)
        self.ui.spinEnd.setRange(*limit)
        self.ui.spinEnd.blockSignals(False)

    def apply_config(self, config: AppConfig) -> None:
        self._config = config
        ui = self.ui
        apply_strings(self, config.section("ui").get("scan_panel", {}))
        texts = config.section("ui").get("scan_panel", {})
        self._fill(ui.comboMode, texts.get("mode_items", {}))
        self._fill(ui.comboMethod, texts.get("method_items", {}))
        self._fill(ui.comboEndMode, texts.get("end_mode_items", {}))
        self._fill(ui.comboEnvelope, texts.get("envelope_items", {}))
        self._fill(ui.comboSource, self._source_items())
        scan = config.section("scan")
        stage = config.section("stage")
        camera = config.section("camera")
        self._exposure_timer.setInterval(int(camera.get("edit_debounce_ms", _EXPOSURE_DEBOUNCE_MS)))
        self.set_travel_range(stage.get("min_um", 0.0), stage.get("max_um", 25_000.0))
        values = (
            (ui.spinStart, scan.get("default_start_um", 1000.0)),
            (ui.spinEnd, scan.get("default_end_um", 1020.0)),
            (ui.spinStep, scan.get("default_step_nm", 87.45)),
            (ui.spinExposure, camera.get("default_exposure_ms", 3.0)),  # follows the camera
            (ui.spinWavelength, scan.get("default_wavelength_nm", 600.0)),
            (ui.spinPrerun, scan.get("default_prerun_um", 5.0)),
        )
        for spin, value in values:
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self._select(ui.comboEnvelope, scan.get("default_envelope", "lsq"))
        self._update_direction()
        self.show_plan(None, [])
        self.reset_progress()

    def _source_items(self) -> dict[str, str]:
        """Labels of the signal sources for the current mode (pixel / strip differ)."""
        texts = self._config.section("ui").get("scan_panel", {}) if self._config else {}
        mode = self.ui.comboMode.currentData()
        return texts.get(f"source_items_{mode}", texts.get("source_items_a_scan", {}))

    def _refill_source(self, _index: int = 0) -> None:
        """Relabel the source choices after a mode change and keep the selected source."""
        combo = self.ui.comboSource
        key = combo.currentData() or ScanSource.DEFAULT.value
        self._fill(combo, self._source_items())
        self._select(combo, key)

    @staticmethod
    def _select(combo: QComboBox, key: str) -> None:
        index = combo.findData(key)
        if index >= 0:
            combo.setCurrentIndex(index)

    # ---- inputs --------------------------------------------------------------------------
    def _sweep(self) -> tuple[float, float]:
        """Where the sweep begins and finishes (a depth is relative to the start, signed)."""
        start, value = self.ui.spinStart.value(), self.ui.spinEnd.value()
        return start, start + value if self._end_mode == "depth" else value

    def _update_direction(self) -> None:
        """Show the direction that follows from the start and end position."""
        start, end = self._sweep()
        direction = ScanDirection.BACKWARD if end < start else ScanDirection.FORWARD
        texts = self._config.section("ui").get("scan_panel", {}) if self._config else {}
        self.ui.valueDirection.setText(texts.get("direction_items", {}).get(direction.value, ""))

    def inputs(self) -> ScanInputs:
        ui = self.ui
        start, end = self._sweep()
        return ScanInputs(
            mode=ScanMode(ui.comboMode.currentData()),
            method=CorrelationMethod(ui.comboMethod.currentData()),
            start_um=start,
            end_um=end,
            step_nm=ui.spinStep.value(),
            exposure_ms=ui.spinExposure.value(),
            wavelength_nm=ui.spinWavelength.value(),
            prerun_um=ui.spinPrerun.value(),
            save_raw=ui.checkSaveRaw.isChecked(),
            envelope=EnvelopeMethod(ui.comboEnvelope.currentData()),
            source=ScanSource(ui.comboSource.currentData() or "default"),
        )

    def set_inputs(self, i: ScanInputs) -> None:
        """Fill all inputs (preset); ``inputs_changed`` is emitted once afterwards."""
        ui = self.ui
        self.blockSignals(True)
        for w in (
            ui.comboMode,
            ui.comboMethod,
            ui.comboEndMode,
            ui.comboEnvelope,
            ui.comboSource,
            ui.spinStart,
            ui.spinEnd,
            ui.spinStep,
            ui.spinExposure,
            ui.spinWavelength,
            ui.spinPrerun,
            ui.checkSaveRaw,
        ):
            w.blockSignals(True)
        self._select(ui.comboMode, i.mode.value)
        self._fill(ui.comboSource, self._source_items())
        self._select(ui.comboSource, i.source.value)
        self._select(ui.comboMethod, i.method.value)
        self._select(ui.comboEndMode, "end")
        self._end_mode = "end"
        self._update_end_range()
        self._select(ui.comboEnvelope, i.envelope.value)
        ui.spinStart.setValue(i.start_um)
        ui.spinEnd.setValue(i.end_um)
        ui.spinStep.setValue(i.step_nm)
        ui.spinExposure.setValue(i.exposure_ms)
        ui.spinWavelength.setValue(i.wavelength_nm)
        ui.spinPrerun.setValue(i.prerun_um)
        ui.checkSaveRaw.setChecked(i.save_raw)
        for w in (
            ui.comboMode,
            ui.comboMethod,
            ui.comboEndMode,
            ui.comboEnvelope,
            ui.comboSource,
            ui.spinStart,
            ui.spinEnd,
            ui.spinStep,
            ui.spinExposure,
            ui.spinWavelength,
            ui.spinPrerun,
            ui.checkSaveRaw,
        ):
            w.blockSignals(False)
        self.blockSignals(False)
        self._update_direction()
        self.inputs_changed.emit()

    def set_start_um(self, value_um: float) -> None:
        self.ui.spinStart.setValue(value_um)

    def show_exposure(self, exposure_ms: float) -> bool:
        """Show the exposure the camera reports (it equals this field). An edit that is still
        waiting to be sent wins. Returns True if the field changed."""
        spin = self.ui.spinExposure
        if self._exposure_timer.isActive() or abs(spin.value() - exposure_ms) < 1e-9:
            return False
        spin.blockSignals(True)
        spin.setValue(exposure_ms)
        spin.blockSignals(False)
        return True

    def set_exposure_range(self, lo_ms: float, hi_ms: float) -> None:
        """Exposure limits of the connected camera."""
        spin = self.ui.spinExposure
        spin.blockSignals(True)
        spin.setRange(lo_ms, hi_ms)
        spin.blockSignals(False)

    def _on_edited(self, *_args: object) -> None:
        self._update_direction()
        self.inputs_changed.emit()

    def _on_end_mode_changed(self, _index: int) -> None:
        """Keep the same end position when switching between 'end' and 'depth'."""
        ui = self.ui
        new_mode = ui.comboEndMode.currentData()
        if new_mode is None or new_mode == self._end_mode:
            return
        start, value = ui.spinStart.value(), ui.spinEnd.value()
        converted = value - start if new_mode == "depth" else start + value
        self._end_mode = new_mode
        self._update_end_range()
        ui.spinEnd.blockSignals(True)
        ui.spinEnd.setValue(converted)
        ui.spinEnd.blockSignals(False)

    # ---- display -------------------------------------------------------------------------
    def show_source(self, text: str) -> None:
        self.ui.valueSource.setText(text)

    def show_plan(self, plan: ScanPlan | None, messages: list[tuple[str, str]]) -> None:
        """Plan summary; ``messages`` are ``(level, text)`` with level error/warning/info."""
        cfg, ui = self._config, self.ui
        values = (
            ui.valuePlanVelocity,
            ui.valuePlanFps,
            ui.valuePlanFrames,
            ui.valuePlanDuration,
            ui.valuePlanSize,
            ui.valuePlanPhase,
            ui.valuePlanContrast,
        )
        if plan is None or cfg is None:
            for label in values:
                label.setText("–")
            ui.valueStepInfo.setText("")
        else:
            roi = plan.camera_roi
            s = plan.settings
            horizontal = s.strip_orientation is StripOrientation.HORIZONTAL
            line = (roi.width if horizontal else roi.height) if s.mode is ScanMode.B_SCAN else 2
            signal_mb = plan.n_frames * (4 * line + 24) / 1e6
            size = (
                cfg.text("scan_panel.size_raw_format", mb=plan.raw_bytes / 1e6)
                if s.save_raw
                else cfg.text("scan_panel.size_signal_format", mb=signal_mb)
            )
            texts = (
                cfg.text("scan_panel.velocity_format", v=plan.velocity_um_s),
                cfg.text("scan_panel.fps_format", v=plan.frame_rate_fps),
                cfg.text("scan_panel.frames_format", n=plan.n_frames),
                cfg.text("scan_panel.duration_format", v=plan.duration_s),
                size,
                cfg.text("scan_panel.phase_format", v=plan.phase_step_deg),
                cfg.text("scan_panel.contrast_format", v=plan.contrast_factor),
            )
            for label, text in zip(values, texts, strict=True):
                label.setText(text)
            if plan.trigger is not None:
                ui.valueStepInfo.setText(
                    cfg.text(
                        "scan_panel.step_info_counts_format",
                        n=plan.trigger.step_counts,
                        v=plan.effective_step_nm,
                    )
                )
            else:
                ui.valueStepInfo.setText(
                    cfg.text("scan_panel.step_info_format", v=plan.effective_step_nm)
                )
        lines = []
        for level, text in messages:
            color = _COLORS.get(level, "")
            style = f' style="color:{color}"' if color else ""
            lines.append(f"<span{style}>{html.escape(text)}</span>")
        ui.valueMessages.setText("<br>".join(lines))

    def set_key_hint(self, hint: str) -> None:
        """`` (⌘↵)`` style suffix appended to the *Start* tooltip."""
        self._key_hint = hint
        self._apply_start_tooltip()

    def _apply_start_tooltip(self) -> None:
        reason, hint = self._start_reason, self._key_hint
        tip = reason or (self.ui.buttonStart.text() if hint else "")
        self.ui.buttonStart.setToolTip(f"{tip}{hint}")

    def set_start_state(self, enabled: bool, reason: str = "") -> None:
        """Enable *Start*; a disabled button shows ``reason`` as tooltip and status."""
        self._start_enabled = enabled
        cfg = self._config
        self.ui.buttonStart.setEnabled(enabled and not self._busy)
        self._start_reason = reason
        self._apply_start_tooltip()
        if not self._busy and cfg is not None:
            self.ui.valueStatus.setText(
                cfg.text("scan_panel.status_idle")
                if enabled
                else cfg.text("scan_panel.status_blocked_format", reason=reason)
            )

    def set_trigger_test_enabled(self, enabled: bool) -> None:
        self._test_enabled = enabled
        self.ui.buttonTriggerTest.setEnabled(enabled and not self._busy)

    def set_busy(self, busy: bool) -> None:
        """Lock the inputs while a scan or test runs; *Abbrechen* is only active then."""
        self._busy = busy
        ui = self.ui
        for w in (
            ui.comboMode,
            ui.comboMethod,
            ui.spinStart,
            ui.buttonStartFromStage,
            ui.comboEndMode,
            ui.spinEnd,
            ui.spinStep,
            ui.spinExposure,
            ui.spinWavelength,
            ui.spinPrerun,
            ui.comboEnvelope,
            ui.checkSaveRaw,
        ):
            w.setEnabled(not busy)
        ui.buttonStart.setEnabled(self._start_enabled and not busy)
        ui.buttonAbort.setEnabled(busy)
        ui.buttonTriggerTest.setEnabled(self._test_enabled and not busy)

    def show_progress(self, fraction: float, text: str) -> None:
        self.ui.progressScan.setValue(round(100 * min(max(fraction, 0.0), 1.0)))
        self.ui.valueStatus.setText(text)

    def show_status_text(self, text: str) -> None:
        self.ui.valueStatus.setText(text)

    def reset_progress(self) -> None:
        self.ui.progressScan.setValue(0)

    def show_trigger_test(self, text: str, ok: bool | None) -> None:
        color = "" if ok is None else ("#208040" if ok else "#d03030")
        self.ui.valueTriggerTest.setText(text)
        self.ui.valueTriggerTest.setStyleSheet(f"color: {color};" if color else "")
