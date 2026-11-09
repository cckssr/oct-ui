"""Auswertung (review) tab: open a measurement file, re-run correlation/processing, re-export."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QWidget

from oct_ui.core.models import (
    CorrelationMethod,
    EnvelopeMethod,
    Measurement,
    ScanMode,
)
from oct_ui.core.pipeline import available_methods, bscan_image, evaluate
from oct_ui.infrastructure import export, storage
from oct_ui.pyqt.analysis_tab_ui import Ui_AnalysisTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.tabs.bscan_tab import lateral_axis
from oct_ui.ui.tabs.registry import TabBase, TabRegistry
from oct_ui.ui.widgets.vscroll import lock_vertical_scroll

_PAGE_EMPTY, _PAGE_ASCAN, _PAGE_BSCAN = 0, 1, 2
_TAB_FILE, _TAB_TOOLS = 0, 1


@TabRegistry.register
class AnalysisTab(TabBase):
    tab_id = "analysis"
    title_key = "tabs.analysis"
    order = 40

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.ui = Ui_AnalysisTab()
        self.ui.setupUi(self)
        cfg = context.config
        self._texts = cfg.section("ui").get("analysis_tab", {})
        apply_strings(self, self._texts)
        self._measurement: Measurement | None = None
        ui = self.ui
        ui.labelEmpty.setText(cfg.text("analysis_tab.empty_text"))
        ui.ascanView.bind(context)  # the A-scan measurement tools of the A-scan tab
        ui.toolsLayout.addWidget(ui.ascanView.take_side_column())  # next to the file controls
        ui.tabsSide.setTabText(_TAB_FILE, cfg.text("analysis_tab.tab_file"))
        ui.tabsSide.setTabText(_TAB_TOOLS, cfg.text("analysis_tab.tab_tools"))
        self._show_tools(False)
        ui.bscanView.set_labels(
            cfg.text("b_scan_tab.plot_title"),
            cfg.text("b_scan_tab.x_label_px"),
            cfg.text("b_scan_tab.y_label"),
            cfg.text("b_scan_tab.profile_title_format"),
            cfg.text("b_scan_tab.profile_x"),
            cfg.text("b_scan_tab.profile_y"),
        )
        ui.valueMarkers.setText(cfg.text("b_scan_tab.marker_none"))
        ui.bscanView.markers_changed.connect(self._on_markers)
        for combo, key in (
            (ui.comboCorrelation, "correlation_items"),
            (ui.comboEnvelope, "envelope_items"),
        ):
            for item_key, text in self._texts.get(key, {}).items():
                combo.addItem(text, item_key)
        lock_vertical_scroll(ui.scrollSide)  # side column: vertical scrolling only
        ui.splitterMain.setSizes([700, 280])
        ui.splitterMain.setStretchFactor(0, 1)  # the result gets the extra space
        ui.splitterMain.setStretchFactor(1, 0)
        ui.groupInfo.toggled.connect(ui.textInfo.setVisible)  # collapsible
        ui.buttonOpen.clicked.connect(self.prompt_open)
        ui.buttonRecompute.clicked.connect(self.recompute)
        ui.buttonSaveResult.clicked.connect(self.save_result)
        ui.buttonExportCsv.clicked.connect(lambda: self._ask_export("csv"))
        ui.buttonExportPng.clicked.connect(lambda: self._ask_export("png"))
        ui.buttonExportTiff.clicked.connect(lambda: self._ask_export("tiff"))
        ui.buttonExportOme.clicked.connect(lambda: self._ask_export("ome"))
        context.session.analysis_requested.connect(self.load_measurement)
        self._set_controls_enabled(False)
        ui.textInfo.setPlainText(cfg.text("analysis_tab.empty_text"))

    # ---- public --------------------------------------------------------------------------
    @property
    def measurement(self) -> Measurement | None:
        return self._measurement

    def open_file(self, path: Path) -> bool:
        """Load a measurement file; shows a message and returns False if it cannot be read."""
        cfg, session = self.context.config, self.context.session
        try:
            m = storage.read_measurement(path, load_frames=False)
        except (OSError, KeyError, ValueError) as exc:
            session.message.emit("error", cfg.message("analysis_open_failed", detail=str(exc)))
            return False
        self.load_measurement(m)
        session.message.emit("info", cfg.message("analysis_opened", path=str(path)))
        return True

    def load_measurement(self, m: Measurement) -> None:
        self._measurement = m
        ui = self.ui
        methods = available_methods(m)
        for i in range(ui.comboCorrelation.count()):
            key = CorrelationMethod(ui.comboCorrelation.itemData(i))
            item = ui.comboCorrelation.model().item(i)
            item.setEnabled(key in methods)
        self._select(ui.comboCorrelation, (m.method_used or m.settings.method).value)
        self._select(ui.comboEnvelope, m.processing.envelope_method.value)
        ui.spinSyncOffset.setValue(float(m.attrs.get("sync_offset_ns", 0.0) or 0.0) / 1e3)
        self._set_controls_enabled(True)
        self._show(m)

    def recompute(self) -> Measurement | None:
        """Re-run correlation and processing of the loaded raw data with the chosen options."""
        cfg, session, m = self.context.config, self.context.session, self._measurement
        if m is None:
            session.message.emit("warning", cfg.message("no_measurement"))
            return None
        ui = self.ui
        method = CorrelationMethod(ui.comboCorrelation.currentData())
        envelope = EnvelopeMethod(ui.comboEnvelope.currentData())
        proc = dataclasses.replace(m.processing, envelope_method=envelope)
        try:
            new = evaluate(
                m,
                method,
                proc,
                sync_offset_ns=ui.spinSyncOffset.value() * 1e3,
                length_scale=float(m.attrs.get("length_scale") or 1.0),
            )
        except ValueError as exc:
            session.message.emit("error", cfg.message("analysis_recompute_failed", detail=str(exc)))
            return None
        self._measurement = new
        self._show(new, keep_markers=True)
        session.message.emit(
            "info",
            cfg.message(
                "analysis_recomputed",
                method=ui.comboCorrelation.currentText(),
                envelope=ui.comboEnvelope.currentText(),
            ),
        )
        return new

    def save_result(self) -> bool:
        """Write the recomputed axis/processed data back into the measurement file."""
        cfg, session, m = self.context.config, self.context.session, self._measurement
        if m is None or not m.path:
            session.message.emit("warning", cfg.message("no_measurement"))
            return False
        try:
            storage.save_derived(m)
        except (OSError, ValueError) as exc:
            session.message.emit("error", cfg.message("analysis_save_failed", detail=str(exc)))
            return False
        session.message.emit("info", cfg.message("analysis_saved", path=m.path))
        return True

    def export(self, kind: str, path: Path) -> Path:
        """``kind``: ``csv`` (A-scan), ``png`` / ``tiff`` / ``ome`` (B-scan)."""
        m = self._measurement
        if m is None:
            raise ValueError(self.context.config.message("no_measurement"))
        is_a = m.settings.mode is ScanMode.A_SCAN
        if (kind == "csv") != is_a and kind != "ome":
            raise ValueError(self.context.config.message("wrong_mode"))
        lateral = self.context.config.get("optics.lateral_um_per_px")
        if kind == "csv":
            return export.export_ascan_csv(path, m)
        if kind == "png":
            return export.export_bscan_png(path, m)
        if kind == "tiff":
            return export.export_bscan_tiff(path, m, lateral_um_per_px=lateral)
        if is_a:
            raise ValueError(self.context.config.message("wrong_mode"))
        return export.export_ome_tiff(path, m, lateral_um_per_px=lateral)

    # ---- display -------------------------------------------------------------------------
    @staticmethod
    def _select(combo, key: str) -> None:
        index = combo.findData(key)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _set_controls_enabled(self, on: bool) -> None:
        ui = self.ui
        for w in (
            ui.comboCorrelation,
            ui.comboEnvelope,
            ui.spinSyncOffset,
            ui.buttonRecompute,
            ui.buttonSaveResult,
            ui.buttonExportCsv,
            ui.buttonExportPng,
            ui.buttonExportTiff,
            ui.buttonExportOme,
        ):
            w.setEnabled(on)

    def _show_tools(self, on: bool) -> None:
        """The A-scan measurement tools only exist while an A-scan is shown."""
        tabs = self.ui.tabsSide
        if not on and tabs.currentIndex() == _TAB_TOOLS:
            tabs.setCurrentIndex(_TAB_FILE)
        tabs.setTabVisible(_TAB_TOOLS, on)

    def _show(self, m: Measurement, keep_markers: bool = False) -> None:
        ui = self.ui
        ui.valueFile.setText(m.path or "")
        ui.textInfo.setPlainText(self._info_text(m))
        self._show_tools(False)
        if m.z_um is None or "envelope" not in m.processed:
            ui.stackedResult.setCurrentIndex(_PAGE_EMPTY)
            return
        try:
            if m.settings.mode is ScanMode.A_SCAN:
                ui.ascanView.set_measurement(m, keep_markers=keep_markers)
                ui.stackedResult.setCurrentIndex(_PAGE_ASCAN)
                self._show_tools(True)
            else:
                z, image = bscan_image(m)
                x0, dx, in_um = lateral_axis(m, self.context.config.get("optics.lateral_um_per_px"))
                ui.bscanView.set_image(z, image, x0, dx, False)
                ui.stackedResult.setCurrentIndex(_PAGE_BSCAN)
        except ValueError:  # nothing valid to show (e.g. a wrong correlation method)
            ui.stackedResult.setCurrentIndex(_PAGE_EMPTY)

    def _on_markers(self, z1: float, z2: float) -> None:
        """Thickness readout between the B-scan markers M1 and M2."""
        self.ui.valueMarkers.setText(
            self.context.config.text("b_scan_tab.marker_format", dz=abs(z2 - z1), z1=z1, z2=z2)
        )

    def _info_text(self, m: Measurement) -> str:
        cfg = self.context.config
        none = cfg.text("analysis_tab.text_none")
        yes, no = cfg.text("analysis_tab.text_yes"), cfg.text("analysis_tab.text_no")
        names = self._texts.get("correlation_items", {})
        modes = self._texts.get("mode_names", {})
        q, s = m.quality, m.settings
        return cfg.text(
            "analysis_tab.info_format",
            name=Path(m.path).name if m.path else none,
            created=m.attrs.get("created", none),
            mode=modes.get(s.mode.value, s.mode.value),
            method=names.get(s.method.value, s.method.value),
            used=names.get(m.method_used.value, m.method_used.value) if m.method_used else none,
            envelope=self._texts.get("envelope_items", {}).get(
                m.processing.envelope_method.value, m.processing.envelope_method.value
            ),
            start=s.start_um,
            end=s.end_um,
            step=m.plan.effective_step_nm,
            exposure=s.exposure_ms,
            wavelength=s.center_wavelength_nm,
            frames=m.n_frames,
            valid=int(m.valid.sum()) if m.valid is not None else none,
            polls=len(m.stage_poll_position_um),
            missed=q.n_missed if q else none,
            ripple=f"{100.0 * q.velocity_ripple_rel:.1f} %" if q else none,
            residual=f"{q.position_residual_rms_nm:.1f} nm" if q else none,
            raw=yes if s.save_raw else no,
            aborted=yes if m.aborted else no,
            notes=", ".join(q.notes) if q and q.notes else none,
        )

    # ---- dialogs -------------------------------------------------------------------------
    def prompt_open(self) -> None:
        """Ask for a measurement file and load it (button and Ctrl+O)."""
        cfg, session = self.context.config, self.context.session
        path, _ = QFileDialog.getOpenFileName(
            self,
            cfg.text("main_window.choose_open_file"),
            str(session.data_dir),
            cfg.text("main_window.file_filter_h5"),
        )
        if path:
            self.open_file(Path(path))

    def _ask_export(self, kind: str) -> None:
        cfg, session, m = self.context.config, self.context.session, self._measurement
        if m is None:
            session.message.emit("warning", cfg.message("no_measurement"))
            return
        suffix, flt = {
            "csv": (".csv", "CSV (*.csv)"),
            "png": (".png", "PNG (*.png)"),
            "tiff": (".tif", "TIFF (*.tif *.tiff)"),
            "ome": (".ome.tif", "OME-TIFF (*.ome.tif *.ome.tiff)"),
        }[kind]
        stem = Path(m.path).stem if m.path else "messung"
        path, _ = QFileDialog.getSaveFileName(
            self,
            cfg.text("main_window.choose_export_file"),
            str(session.data_dir / (stem + suffix)),
            flt,
        )
        if not path:
            return
        try:
            out = self.export(kind, Path(path))
        except (OSError, ValueError) as exc:
            session.message.emit("error", cfg.message("export_failed", detail=str(exc)))
        else:
            session.message.emit("info", cfg.message("export_done", path=str(out)))
