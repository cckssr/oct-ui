"""A-scan tab: interferogram + envelope, peaks, markers, group index, spectrum, quality."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHeaderView,
    QTableWidgetItem,
    QWidget,
)

from oct_ui.core import analysis
from oct_ui.core.models import Measurement, ScanMode
from oct_ui.core.pipeline import sorted_valid
from oct_ui.infrastructure import export
from oct_ui.pyqt.a_scan_tab_ui import Ui_AScanTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.tabs.registry import TabBase, TabRegistry
from oct_ui.ui.widgets.vscroll import lock_vertical_scroll

_SPECTRUM_BAND_NM = (400.0, 900.0)


@TabRegistry.register
class AScanTab(TabBase):
    tab_id = "a_scan"
    title_key = "tabs.a_scan"
    order = 20

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.ui = Ui_AScanTab()
        self.ui.setupUi(self)
        cfg = context.config
        self._texts = cfg.section("ui").get("a_scan_tab", {})
        apply_strings(self, self._texts)
        ui = self.ui
        self._measurement: Measurement | None = None
        self._peaks: list[analysis.PeakInfo] = []
        self._zero_um = 0.0
        self._ready = False

        ui.ascanPlot.set_labels(
            cfg.text("a_scan_tab.plot_title"),
            "",
            cfg.text("a_scan_tab.plot_y"),
            cfg.text("a_scan_tab.signal_name"),
            cfg.text("a_scan_tab.envelope_name"),
            self._texts.get("marker_names"),
        )
        ui.spectrumPlot.set_labels(
            cfg.text("a_scan_tab.spectrum_title"),
            cfg.text("a_scan_tab.spectrum_x"),
            cfg.text("a_scan_tab.spectrum_y"),
        )
        ui.tablePeaks.setColumnCount(3)
        ui.tablePeaks.setHorizontalHeaderLabels(self._texts.get("peak_headers", ["", "", ""]))
        ui.tablePeaks.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        ui.tablePeaks.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        ui.tablePeaks.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        ui.tablePeaks.setMaximumHeight(150)
        ui.spinGroupIndex.setValue(cfg.get("analysis.default_group_index", 1.5))
        lock_vertical_scroll(ui.scrollSide)  # analysis column: vertical scrolling only
        ui.splitterMain.setSizes([700, 330])
        self._fill_zero_items()
        self._set_empty()

        ui.comboZero.currentIndexChanged.connect(self._redraw)
        ui.checkLog.toggled.connect(self._redraw)
        ui.ascanPlot.markers_changed.connect(self._update_readouts)
        ui.checkMarker3.toggled.connect(self._on_marker3_toggled)
        ui.spinGroupIndex.valueChanged.connect(self._update_readouts)
        for spin in (ui.spinOptical, ui.spinMechanical, ui.spinOuter, ui.spinAir):
            spin.valueChanged.connect(self._update_group_index)
        ui.spinFringes.valueChanged.connect(self._update_readouts)
        ui.buttonFromMarkers.clicked.connect(self._optical_from_markers)
        ui.buttonApplyIndex.clicked.connect(self._apply_index)
        ui.buttonExportCsv.clicked.connect(self._on_export_csv)
        ui.buttonOpenAnalysis.clicked.connect(self._on_open_analysis)
        context.scan.scan_finished.connect(self._on_scan_finished)
        context.session.marks_changed.connect(self._fill_zero_items)
        self._ready = True

    # ---- public --------------------------------------------------------------------------
    @property
    def measurement(self) -> Measurement | None:
        return self._measurement

    def set_measurement(self, m: Measurement) -> None:
        """Show a processed A-scan measurement (new scan or loaded file)."""
        if m.settings.mode is not ScanMode.A_SCAN or m.z_um is None:
            return
        self._measurement = m
        z, env = sorted_valid(m, "envelope")
        cfg = self.context.config.section("analysis")
        self._peaks = analysis.detect_peaks(
            z, env, cfg.get("min_peak_distance_um", 20.0), cfg.get("peak_rel_height", 0.1)
        )
        self.ui.valueFile.setText(Path(m.path).name if m.path else "")
        self._zero_um = self._current_zero()
        self._place_default_markers(z)
        self._redraw()
        self._show_quality(m)

    def export_csv(self, path: Path) -> Path:
        if self._measurement is None:
            raise ValueError(self.context.config.message("no_measurement"))
        return export.export_ascan_csv(path, self._measurement)

    # ---- zero selection ------------------------------------------------------------------
    def _fill_zero_items(self) -> None:
        cfg = self.context.config
        combo = self.ui.comboZero
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for key, text in self._texts.get("zero_items", {}).items():
            combo.addItem(text, key)
        for mark in self.context.session.marks:
            combo.addItem(cfg.text("a_scan_tab.zero_mark_format", name=mark.name), mark.position_um)
        index = combo.findData(previous) if previous is not None else 0
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)
        if self._ready:
            self._redraw()

    def _current_zero(self) -> float:
        m, key = self._measurement, self.ui.comboZero.currentData()
        if isinstance(key, float):
            return key
        if key == "first_peak" and self._peaks:
            return self._peaks[0].position_um
        if key == "absolute" or m is None:
            return 0.0
        return m.settings.start_um

    def _zero_label(self) -> str:
        key = self.ui.comboZero.currentData()
        cfg = self.context.config
        if isinstance(key, float):
            return self.ui.comboZero.currentText()
        return cfg.text(f"a_scan_tab.zero_label_{key}")

    # ---- drawing -------------------------------------------------------------------------
    def _set_empty(self) -> None:
        self.ui.ascanPlot.clear_data()
        self.ui.spectrumPlot.clear_data()
        self.ui.tablePeaks.setRowCount(0)
        for name in ("Marker1", "Marker2", "Marker3", "Delta12", "Delta23", "Geometric"):
            getattr(self.ui, f"value{name}").setText(self._missing())
        for i in range(3):
            self.ui.ascanPlot.set_marker(i, None)
        for name in (
            "Centroid",
            "Bandwidth",
            "LcTheory",
            "LcMeasured",
            "QualityMethod",
            "QualityMissed",
            "QualityRipple",
            "QualityResidual",
            "QualityNotes",
        ):
            getattr(self.ui, f"value{name}").setText(self._missing())
        self.ui.valueFile.setText(self.context.config.text("a_scan_tab.empty_text"))

    def _missing(self) -> str:
        return self.context.config.text("a_scan_tab.value_missing")

    def _marker_abs(self) -> list[float | None]:
        plot = self.ui.ascanPlot
        return [
            None if (p := plot.marker_position(i)) is None else p + self._zero_um for i in range(3)
        ]

    def _place_default_markers(self, z: np.ndarray) -> None:
        """Markers on the two strongest peaks (or at 1/4 and 3/4 of the range)."""
        if len(self._peaks) >= 2:
            strongest = sorted(self._peaks, key=lambda p: p.amplitude, reverse=True)[:2]
            positions = sorted(p.position_um for p in strongest)
        else:
            positions = [float(z[0] + 0.25 * np.ptp(z)), float(z[0] + 0.75 * np.ptp(z))]
        plot = self.ui.ascanPlot
        for i, pos in enumerate(positions):
            plot.set_marker(i, pos - self._zero_um)
        plot.set_marker(2, None)
        self.ui.checkMarker3.blockSignals(True)
        self.ui.checkMarker3.setChecked(False)
        self.ui.checkMarker3.blockSignals(False)

    def _redraw(self, *_args: object) -> None:
        m = self._measurement
        if m is None:
            return
        cfg, ui = self.context.config, self.ui
        old = self._marker_abs()
        self._zero_um = self._current_zero()
        z_env, env = sorted_valid(m, "envelope")
        z_sig, sig = sorted_valid(m, "signal")
        log = ui.checkLog.isChecked()
        plot = ui.ascanPlot
        plot.set_data(z_sig - self._zero_um, sig, z_env - self._zero_um, env, log=log)
        plot.set_x_label(cfg.text("a_scan_tab.plot_x_format", zero=self._zero_label()))
        plot.set_y_label(cfg.text("a_scan_tab.plot_y_log" if log else "a_scan_tab.plot_y"))
        if self._peaks:
            plot.set_peaks(
                np.array([p.position_um for p in self._peaks]) - self._zero_um,
                np.array([p.amplitude for p in self._peaks]),
            )
        for i, pos in enumerate(old):
            plot.set_marker(i, None if pos is None else pos - self._zero_um)
        self._fill_peak_table()
        self._show_spectrum(z_sig, sig)
        self._update_readouts()

    def _fill_peak_table(self) -> None:
        table = self.ui.tablePeaks
        table.setRowCount(len(self._peaks))
        for row, p in enumerate(self._peaks):
            for col, text in enumerate(
                (
                    f"{p.position_um - self._zero_um:.2f}",
                    f"{p.amplitude:.1f}",
                    f"{p.fwhm_um:.2f}" if np.isfinite(p.fwhm_um) else self._missing(),
                )
            ):
                table.setItem(row, col, QTableWidgetItem(text))

    def _show_spectrum(self, z: np.ndarray, signal: np.ndarray) -> None:
        cfg, ui = self.context.config, self.ui
        ui.spectrumPlot.clear_data()
        for name in ("Centroid", "Bandwidth", "LcTheory", "LcMeasured"):
            getattr(ui, f"value{name}").setText(self._missing())
        if not self._peaks or len(z) < 16:
            return
        main = max(self._peaks, key=lambda p: p.amplitude)
        min_window = cfg.get("analysis.spectrum_min_window_um", 6.0)
        window = max(8.0 * main.fwhm_um, min_window) if np.isfinite(main.fwhm_um) else 20.0
        try:
            wl, density = analysis.spectrum_from_interferogram(
                z, signal, center_um=main.position_um, window_um=window
            )
        except ValueError:
            return
        band = (wl >= _SPECTRUM_BAND_NM[0]) & (wl <= _SPECTRUM_BAND_NM[1])
        if band.sum() < 5 or not np.any(density[band] > 0):
            return
        wl, density = wl[band], density[band]
        centroid = analysis.centroid_wavelength(wl, density)
        bandwidth = analysis.spectral_bandwidth_fwhm(wl, density)
        ui.spectrumPlot.set_spectrum(wl, density, centroid)
        ui.valueCentroid.setText(cfg.text("a_scan_tab.value_nm_format", v=centroid))
        if np.isfinite(bandwidth) and bandwidth > 0:
            theory = analysis.theoretical_coherence_length_um(centroid, bandwidth)
            ui.valueBandwidth.setText(cfg.text("a_scan_tab.value_nm_format", v=bandwidth))
            ui.valueLcTheory.setText(cfg.text("a_scan_tab.value_um_format", v=theory))
        if np.isfinite(main.fwhm_um):
            ui.valueLcMeasured.setText(cfg.text("a_scan_tab.value_um_format", v=main.fwhm_um))

    def _show_quality(self, m: Measurement) -> None:
        cfg, ui, q = self.context.config, self.ui, m.quality
        method = (m.method_used or m.settings.method).value
        method_text = self.context.config.get(f"ui.analysis_tab.correlation_items.{method}", method)
        envelope = cfg.get(f"ui.analysis_tab.envelope_items.{m.processing.envelope_method.value}")
        ui.valueQualityMethod.setText(
            cfg.text("a_scan_tab.method_format", method=method_text, envelope=envelope)
        )
        if q is None:
            return
        ui.valueQualityMissed.setText(str(q.n_missed))
        ui.valueQualityRipple.setText(
            cfg.text("a_scan_tab.ripple_format", v=100.0 * q.velocity_ripple_rel)
        )
        ui.valueQualityResidual.setText(
            cfg.text("a_scan_tab.residual_format", v=q.position_residual_rms_nm)
        )
        ui.valueQualityNotes.setText(", ".join(q.notes) if q.notes else self._missing())

    # ---- markers and calculators ---------------------------------------------------------
    def _on_marker3_toggled(self, on: bool) -> None:
        plot = self.ui.ascanPlot
        if on:
            lo, hi = plot.view_range()
            first, second = plot.marker_position(0), plot.marker_position(1)
            default = (second + (hi - second) * 0.3) if second is not None else 0.5 * (lo + hi)
            plot.set_marker(2, default if first is not None else 0.5 * (lo + hi))
        else:
            plot.set_marker(2, None)
        self._update_readouts()

    def _marker_values(self) -> list[float | None]:
        return [self.ui.ascanPlot.marker_position(i) for i in range(3)]

    def _delta(self, a: int, b: int) -> float | None:
        values = self._marker_values()
        return None if values[a] is None or values[b] is None else abs(values[b] - values[a])

    def _update_readouts(self, *_args: object) -> None:
        cfg, ui = self.context.config, self.ui
        fmt = "a_scan_tab.value_um_format"
        for i, label in enumerate((ui.valueMarker1, ui.valueMarker2, ui.valueMarker3)):
            value = self._marker_values()[i]
            label.setText(self._missing() if value is None else cfg.text(fmt, v=value))
        d12, d23 = self._delta(0, 1), self._delta(1, 2)
        ui.valueDelta12.setText(self._missing() if d12 is None else cfg.text(fmt, v=d12))
        ui.valueDelta23.setText(self._missing() if d23 is None else cfg.text(fmt, v=d23))
        n_g = ui.spinGroupIndex.value()
        ui.valueGeometric.setText(
            self._missing()
            if d12 is None
            else cfg.text(fmt, v=analysis.optical_to_geometric_um(d12, n_g))
        )
        if d12 is not None and ui.spinFringes.value() > 0:
            wavelength = analysis.wavelength_from_fringe_count(d12, ui.spinFringes.value())
            ui.valueWavelength.setText(cfg.text("a_scan_tab.value_nm_format", v=wavelength))
        else:
            ui.valueWavelength.setText(self._missing())

    def _update_group_index(self, *_args: object) -> None:
        cfg, ui = self.context.config, self.ui
        fmt = "a_scan_tab.value_ng_format"
        z_g, s_g = ui.spinOptical.value(), ui.spinMechanical.value()
        ui.valueNg66.setText(
            cfg.text(fmt, v=analysis.group_index_eq66(z_g, s_g))
            if z_g > 0 and s_g > 0
            else self._missing()
        )
        z_1, z_a = ui.spinOuter.value(), ui.spinAir.value()
        ui.valueNg67.setText(
            cfg.text(fmt, v=analysis.group_index_eq67(z_g, z_1, z_a))
            if z_g > 0 and z_1 - z_a > 0
            else self._missing()
        )

    def group_index_eq66(self) -> float | None:
        z_g, s_g = self.ui.spinOptical.value(), self.ui.spinMechanical.value()
        return analysis.group_index_eq66(z_g, s_g) if z_g > 0 and s_g > 0 else None

    def _optical_from_markers(self) -> None:
        d12 = self._delta(0, 1)
        if d12 is not None:
            self.ui.spinOptical.setValue(d12)

    def _apply_index(self) -> None:
        n_g = self.group_index_eq66()
        if n_g is not None:
            self.ui.spinGroupIndex.setValue(min(max(n_g, 1.0), 4.0))

    # ---- scan results and actions ---------------------------------------------------------
    def _on_scan_finished(self, m: Measurement) -> None:
        if not m.aborted and m.settings.mode is ScanMode.A_SCAN:
            self.set_measurement(m)

    def _on_export_csv(self) -> None:
        cfg, session = self.context.config, self.context.session
        if self._measurement is None:
            session.message.emit("warning", cfg.message("no_measurement"))
            return
        name = (Path(self._measurement.path).stem if self._measurement.path else "a_scan") + ".csv"
        path, _ = QFileDialog.getSaveFileName(
            self,
            cfg.text("main_window.choose_export_file"),
            str(session.data_dir / name),
            "CSV (*.csv)",
        )
        if not path:
            return
        try:
            out = self.export_csv(Path(path))
        except (OSError, ValueError) as exc:
            session.message.emit("error", cfg.message("export_failed", detail=str(exc)))
        else:
            session.message.emit("info", cfg.message("export_done", path=str(out)))

    def _on_open_analysis(self) -> None:
        if self._measurement is not None:
            self.context.session.analysis_requested.emit(self._measurement)
