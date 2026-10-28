"""B-scan tab: x-z envelope image, linear/log display, column profile, markers, export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QWidget

from oct_ui.core.models import Measurement, ScanMode
from oct_ui.core.pipeline import bscan_image
from oct_ui.infrastructure import export
from oct_ui.pyqt.b_scan_tab_ui import Ui_BScanTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.tabs.registry import TabBase, TabRegistry


def lateral_axis(m: Measurement, um_per_px: float | None) -> tuple[float, float, bool]:
    """``(x_origin, x_step, in_um)`` of the image columns: sensor pixels, or micrometres if a
    lateral scale is known (stored in the file or configured)."""
    start_px = m.lateral_start_px
    scale = m.attrs.get("lateral_um_per_px") or um_per_px
    if scale:
        return start_px * scale, float(scale), True
    return float(start_px), 1.0, False


@TabRegistry.register
class BScanTab(TabBase):
    tab_id = "b_scan"
    title_key = "tabs.b_scan"
    order = 30

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.ui = Ui_BScanTab()
        self.ui.setupUi(self)
        cfg = context.config
        apply_strings(self, cfg.section("ui").get("b_scan_tab", {}))
        self._measurement: Measurement | None = None
        ui = self.ui
        ui.bscanView.set_labels(
            cfg.text("b_scan_tab.plot_title"),
            cfg.text("b_scan_tab.x_label_px"),
            cfg.text("b_scan_tab.y_label"),
            cfg.text("b_scan_tab.profile_title_format"),
            cfg.text("b_scan_tab.profile_x"),
            cfg.text("b_scan_tab.profile_y"),
        )
        ui.valueInfo.setText(cfg.text("b_scan_tab.empty_text"))
        ui.valueMarkers.setText(cfg.text("b_scan_tab.marker_none"))
        ui.checkLog.toggled.connect(self._redraw)
        ui.buttonAutoLevels.clicked.connect(ui.bscanView.auto_levels)
        ui.bscanView.markers_changed.connect(self._on_markers)
        ui.buttonExportPng.clicked.connect(lambda: self._ask_export("png"))
        ui.buttonExportTiff.clicked.connect(lambda: self._ask_export("tiff"))
        ui.buttonExportOme.clicked.connect(lambda: self._ask_export("ome"))
        ui.buttonExportRaw.clicked.connect(lambda: self._ask_export("raw"))
        ui.buttonOpenAnalysis.clicked.connect(self._on_open_analysis)
        context.scan.scan_finished.connect(self._on_scan_finished)

    # ---- public --------------------------------------------------------------------------
    @property
    def measurement(self) -> Measurement | None:
        return self._measurement

    def set_measurement(self, m: Measurement) -> None:
        if m.settings.mode is not ScanMode.B_SCAN or m.z_um is None:
            return
        self._measurement = m
        cfg, s = self.context.config, m.settings
        method = (m.method_used or s.method).value
        orientation = cfg.text(f"scan_panel.orientation_{s.strip_orientation.value}")
        method_text = cfg.get(f"ui.analysis_tab.correlation_items.{method}", method)
        region = m.plan.region
        if region is not None:
            info = cfg.text(
                "b_scan_tab.info_roi_format",
                method=method_text,
                orientation=orientation,
                x0=region.x0,
                x1=region.x1,
                y0=region.y0,
                y1=region.y1,
            )
        else:
            info = cfg.text(
                "b_scan_tab.info_format",
                method=method_text,
                orientation=orientation,
                center=s.strip_center,
                width=s.strip_width,
            )
        self.ui.valueInfo.setText(info)
        self._redraw()

    def export_png(self, path: Path) -> Path:
        m = self._require()
        return export.export_bscan_png(
            path, m, log=self.ui.checkLog.isChecked(), levels=self.ui.bscanView.levels()
        )

    def export_tiff(self, path: Path) -> Path:
        m = self._require()
        return export.export_bscan_tiff(
            path,
            m,
            log=self.ui.checkLog.isChecked(),
            lateral_um_per_px=self.context.config.get("optics.lateral_um_per_px"),
        )

    def export_raw(self, path: Path) -> Path:
        return export.export_bscan_raw_csv(path, self._require())

    def export_ome(self, path: Path) -> Path:
        return export.export_ome_tiff(
            path,
            self._require(),
            lateral_um_per_px=self.context.config.get("optics.lateral_um_per_px"),
        )

    # ---- drawing -------------------------------------------------------------------------
    def _require(self) -> Measurement:
        if self._measurement is None:
            raise ValueError(self.context.config.message("no_measurement"))
        return self._measurement

    def _redraw(self, *_args: object) -> None:
        m = self._measurement
        if m is None:
            return
        cfg, ui = self.context.config, self.ui
        log = ui.checkLog.isChecked()
        z, image = bscan_image(m, log=log)
        x0, dx, in_um = lateral_axis(m, cfg.get("optics.lateral_um_per_px"))
        ui.bscanView.set_image(z, image, x0, dx, log)
        ui.bscanView.set_labels(
            cfg.text("b_scan_tab.plot_title"),
            cfg.text("b_scan_tab.x_label_um" if in_um else "b_scan_tab.x_label_px"),
            cfg.text("b_scan_tab.y_label"),
            cfg.text("b_scan_tab.profile_title_format"),
            cfg.text("b_scan_tab.profile_x"),
            cfg.text("b_scan_tab.profile_y_log" if log else "b_scan_tab.profile_y"),
        )

    def _on_markers(self, z1: float, z2: float) -> None:
        cfg = self.context.config
        self.ui.valueMarkers.setText(
            cfg.text("b_scan_tab.marker_format", dz=abs(z2 - z1), z1=z1, z2=z2)
        )

    # ---- scan results and actions --------------------------------------------------------
    def _on_scan_finished(self, m: Measurement) -> None:
        if not m.aborted and m.settings.mode is ScanMode.B_SCAN:
            self.set_measurement(m)

    def _ask_export(self, kind: str) -> None:
        cfg, session = self.context.config, self.context.session
        if self._measurement is None:
            session.message.emit("warning", cfg.message("no_measurement"))
            return
        suffix, flt, fn = {
            "png": (".png", "PNG (*.png)", self.export_png),
            "tiff": (".tif", "TIFF (*.tif *.tiff)", self.export_tiff),
            "ome": (".ome.tif", "OME-TIFF (*.ome.tif *.ome.tiff)", self.export_ome),
            "raw": ("_raw.csv", "CSV (*.csv)", self.export_raw),
        }[kind]
        stem = Path(self._measurement.path).stem if self._measurement.path else "b_scan"
        path, _ = QFileDialog.getSaveFileName(
            self,
            cfg.text("main_window.choose_export_file"),
            str(session.data_dir / (stem + suffix)),
            flt,
        )
        if not path:
            return
        try:
            out = fn(Path(path))
        except (OSError, ValueError) as exc:
            session.message.emit("error", cfg.message("export_failed", detail=str(exc)))
        else:
            session.message.emit("info", cfg.message("export_done", path=str(out)))

    def _on_open_analysis(self) -> None:
        if self._measurement is not None:
            self.context.session.analysis_requested.emit(self._measurement)
