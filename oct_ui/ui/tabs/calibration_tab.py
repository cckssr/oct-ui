"""Calibration tab (CONCEPT 4.4): sync offset (forward/backward A-scan) and length scale
(532 nm laser fringe period), active values with date."""

from __future__ import annotations

from datetime import datetime

import numpy as np
from PySide6.QtWidgets import QWidget

from oct_ui.infrastructure.calibration import LengthCalibrationResult, SyncCalibrationResult
from oct_ui.pyqt.calibration_tab_ui import Ui_CalibrationTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.controllers.scan_controller import CALIBRATING
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.tabs.registry import TabBase, TabRegistry
from oct_ui.ui.widgets.vscroll import lock_vertical_scroll


def _fmt_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return iso


@TabRegistry.register
class CalibrationTab(TabBase):
    tab_id = "calibration"
    title_key = "tabs.calibration"
    order = 50

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.ui = Ui_CalibrationTab()
        self.ui.setupUi(self)
        cfg, ctrl = context.config, context.calibration
        apply_strings(self, cfg.section("ui").get("calibration_tab", {}))
        ui = self.ui
        lock_vertical_scroll(ui.scrollCalibration)
        ui.syncPlot.set_labels(
            cfg.text("calibration_tab.sync_plot_title"),
            cfg.text("calibration_tab.position_axis"),
            cfg.text("calibration_tab.envelope_axis"),
        )
        ui.lengthPlot.set_labels(
            cfg.text("calibration_tab.length_plot_title"),
            cfg.text("calibration_tab.position_axis"),
            cfg.text("calibration_tab.period_axis"),
        )
        for key, text in (
            cfg.section("ui").get("calibration_tab", {}).get("world_items", {}).items()
        ):
            ui.comboWorld.addItem(text, key)
        ui.comboWorld.setCurrentIndex(
            max(0, ui.comboWorld.findData(cfg.get("simulation.world_preset", "default")))
        )
        ui.valueLengthHint.setText(
            cfg.text("calibration_tab.length_hint", wavelength=ctrl.wavelength_nm)
        )
        ui.groupLength.setTitle(
            cfg.text("calibration_tab.groupLength", wavelength=ctrl.wavelength_nm)
        )
        self._clear_results()
        self._show_active()

        ui.buttonSyncStart.clicked.connect(self._on_sync_start)
        ui.buttonLengthStart.clicked.connect(self._on_length_start)
        ui.buttonSyncApply.clicked.connect(ctrl.apply_sync)
        ui.buttonLengthApply.clicked.connect(ctrl.apply_length)
        ui.buttonReset.clicked.connect(ctrl.reset)
        ui.buttonCalibrationAbort.clicked.connect(ctrl.abort)
        ui.comboWorld.currentIndexChanged.connect(
            lambda: ctrl.set_simulation_world(ui.comboWorld.currentData())
        )
        ctrl.sync_finished.connect(self._show_sync)
        ctrl.length_finished.connect(self._show_length)
        ctrl.aborted.connect(self._on_aborted)
        ctrl.failed.connect(self._on_failed)
        context.session.calibration_changed.connect(self._show_active)
        context.scan.state_changed.connect(self._update_controls)
        context.scan.progress.connect(self._on_progress)
        context.connection.state_changed.connect(self._update_controls)
        context.stage.status_updated.connect(self._update_controls)
        self._update_controls()

    # ---- state ---------------------------------------------------------------------------
    def _update_controls(self, *_args: object) -> None:
        ctx, ui = self.context, self.ui
        idle = not ctx.scan.is_busy
        ready = idle and ctx.camera.is_attached and ctx.stage.moves_allowed
        ctrl = ctx.calibration
        ui.buttonSyncStart.setEnabled(ready)
        ui.buttonLengthStart.setEnabled(ready)
        ui.buttonSyncApply.setEnabled(idle and ctrl.pending_sync is not None)
        ui.buttonLengthApply.setEnabled(idle and ctrl.pending_length is not None)
        ui.buttonReset.setEnabled(idle)
        ui.buttonCalibrationAbort.setEnabled(ctx.scan.state == CALIBRATING)
        for widget in (ui.spinLengthStart, ui.spinLengthEnd, ui.spinLengthStep, ui.comboWorld):
            widget.setEnabled(idle)
        simulated = ctrl.simulated
        ui.labelWorld.setVisible(simulated)
        ui.comboWorld.setVisible(simulated)

    def _on_progress(self, fraction: float, frames: int, _pos: float, phase: str) -> None:
        if self.context.scan.state != CALIBRATING:
            return
        cfg, ui = self.context.config, self.ui
        ui.progressCalibration.setValue(round(100 * fraction))
        text = (
            cfg.text("scan_panel.phase_scanning_format", frames=frames)
            if phase == "scanning"
            else cfg.text(f"scan_panel.phase_{phase}")
        )
        ui.valueCalibrationStatus.setText(text)

    def _on_aborted(self) -> None:
        self.ui.progressCalibration.setValue(0)
        self.ui.valueCalibrationStatus.setText(
            self.context.config.text("calibration_tab.status_aborted")
        )
        self._update_controls()

    def _on_failed(self, key: str, detail: str) -> None:
        self.ui.progressCalibration.setValue(0)
        self.ui.valueCalibrationStatus.setText(self.context.config.message(key, detail=detail))
        self._update_controls()

    # ---- actions -------------------------------------------------------------------------
    def _on_sync_start(self) -> None:
        ctx = self.context
        self.ui.syncPlot.clear_data()
        self._clear_sync()
        if ctx.calibration.start_sync():
            self.ui.valueCalibrationStatus.setText(ctx.config.text("calibration_tab.sync_running"))

    def _on_length_start(self) -> None:
        ctx, ui = self.context, self.ui
        ui.lengthPlot.clear_data()
        self._clear_length()
        started = ctx.calibration.start_length(
            ui.spinLengthStart.value(), ui.spinLengthEnd.value(), ui.spinLengthStep.value()
        )
        if started:
            ui.valueCalibrationStatus.setText(ctx.config.text("calibration_tab.length_running"))

    # ---- display -------------------------------------------------------------------------
    def _missing(self) -> str:
        return self.context.config.text("calibration_tab.value_missing")

    def _clear_sync(self) -> None:
        for label in (self.ui.valueSyncFwd, self.ui.valueSyncBwd, self.ui.valueSyncOffset):
            label.setText(self._missing())

    def _clear_length(self) -> None:
        ui = self.ui
        for label in (ui.valuePeriod, ui.valueScale, ui.valueFringes, ui.valueUniformity):
            label.setText(self._missing())

    def _clear_results(self) -> None:
        self._clear_sync()
        self._clear_length()
        self.ui.valueSyncHint.setText(self.context.config.text("calibration_tab.sync_hint"))

    def _show_active(self, *_args: object) -> None:
        cfg, ui = self.context.config, self.ui
        cal = self.context.session.calibration
        ui.valueActiveSync.setText(
            cfg.text("calibration_tab.sync_format", v=cal.sync_offset_ns * 1e-3)
        )
        ui.valueActiveScale.setText(
            cfg.text(
                "calibration_tab.scale_format", v=cal.length_scale, ppm=(cal.length_scale - 1) * 1e6
            )
        )
        ui.valueActiveDate.setText(
            _fmt_date(cal.date) if cal.date else cfg.text("calibration_tab.no_date")
        )
        self._update_controls()

    def _show_sync(self, result: SyncCalibrationResult) -> None:
        cfg, ui = self.context.config, self.ui
        s = result.sync
        ui.valueSyncFwd.setText(cfg.text("calibration_tab.position_format", v=s.z_fwd_um))
        ui.valueSyncBwd.setText(cfg.text("calibration_tab.position_format", v=s.z_bwd_um))
        ui.valueSyncOffset.setText(cfg.text("calibration_tab.sync_format", v=s.offset_ns * 1e-3))
        ui.syncPlot.set_curve(
            0, result.z_fwd_um, result.env_fwd, cfg.text("calibration_tab.name_forward"), False
        )
        ui.syncPlot.set_curve(
            1, result.z_bwd_um, result.env_bwd, cfg.text("calibration_tab.name_backward"), False
        )
        ui.syncPlot.set_lines([s.z_fwd_um, s.z_bwd_um])
        ui.valueCalibrationStatus.setText(cfg.text("calibration_tab.sync_done"))
        ui.progressCalibration.setValue(100)
        self._update_controls()

    def _show_length(self, result: LengthCalibrationResult) -> None:
        cfg, ui = self.context.config, self.ui
        r = result.length
        ui.valuePeriod.setText(
            cfg.text("calibration_tab.period_format", v=r.period_nm, nominal=r.expected_period_nm)
        )
        ui.valueScale.setText(
            cfg.text("calibration_tab.scale_result_format", v=r.scale, pct=100 * r.deviation_rel)
        )
        ui.valueFringes.setText(
            cfg.text("calibration_tab.fringes_format", n=r.n_fringes, span=r.span_um)
        )
        ui.valueUniformity.setText(
            cfg.text("calibration_tab.uniformity_format", v=100 * r.uniformity_rel)
            if np.isfinite(r.uniformity_rel)
            else self._missing()
        )
        ui.lengthPlot.set_curve(0, r.local_z_um, r.local_period_nm, "", True)
        ui.lengthPlot.set_lines([], [r.period_nm, r.expected_period_nm])
        ui.valueCalibrationStatus.setText(cfg.text("calibration_tab.length_done"))
        ui.progressCalibration.setValue(100)
        self._update_controls()
