"""A-scan tab: shows the result of a fresh A-scan with the shared analysis view."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QWidget

from oct_ui.core.models import Measurement, ScanMode
from oct_ui.infrastructure import export
from oct_ui.pyqt.a_scan_tab_ui import Ui_AScanTab
from oct_ui.ui.context import AppContext
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.tabs.registry import TabBase, TabRegistry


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
        apply_strings(self, cfg.section("ui").get("a_scan_actions", {}))
        ui = self.ui
        self.view = ui.ascanView  # the analysis column and plots, shared with the review tab
        self.view.bind(context)
        self._measurement: Measurement | None = None
        ui.valueFile.setText(cfg.text("a_scan_tab.empty_text"))

        ui.buttonExportCsv.clicked.connect(self._on_export_csv)
        ui.buttonOpenAnalysis.clicked.connect(self._on_open_analysis)
        context.scan.scan_finished.connect(self._on_scan_finished)

    # ---- public --------------------------------------------------------------------------
    @property
    def measurement(self) -> Measurement | None:
        return self._measurement

    def set_measurement(self, m: Measurement) -> None:
        """Show a processed A-scan measurement (new scan or loaded file)."""
        if m.settings.mode is not ScanMode.A_SCAN or m.z_um is None:
            return
        self.view.set_measurement(m)
        self._measurement = m
        self.ui.valueFile.setText(Path(m.path).name if m.path else "")

    def export_csv(self, path: Path) -> Path:
        if self._measurement is None:
            raise ValueError(self.context.config.message("no_measurement"))
        return export.export_ascan_csv(path, self._measurement)

    def group_index_eq66(self) -> float | None:
        return self.view.group_index_eq66()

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
