"""Main window: toolbar, device/camera/stage dock, tab registry, status bar."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QFileDialog, QLabel, QMainWindow

from oct_ui.core.models import Measurement, ScanMode
from oct_ui.infrastructure.calibration import load_calibration
from oct_ui.infrastructure.config import AppConfig
from oct_ui.infrastructure.logging import get_logger, user_data_dir
from oct_ui.pyqt.main_window_ui import Ui_MainWindow
from oct_ui.ui.context import AppContext
from oct_ui.ui.controllers.calibration_controller import CalibrationController
from oct_ui.ui.controllers.camera_controller import CameraController
from oct_ui.ui.controllers.connection_controller import ConnectionController, DeviceFactory
from oct_ui.ui.controllers.live_controller import LiveController
from oct_ui.ui.controllers.scan_controller import ScanController
from oct_ui.ui.controllers.stage_controller import StageController
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.tabs import TabBase, TabRegistry
from oct_ui.ui.widgets.vscroll import lock_vertical_scroll

_log = get_logger("main_window")
_MESSAGE_MS = 6000


class MainWindow(QMainWindow):
    def __init__(
        self,
        config: AppConfig,
        simulate: bool = False,
        factory: DeviceFactory | None = None,
        persist: bool = True,
    ) -> None:
        super().__init__()
        self.config = config
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        apply_strings(self, config.section("ui").get("main_window", {}))

        data_dir = Path(config.get("application.data_dir") or Path.home() / "OCT-UI-Daten")
        marks_file = user_data_dir() / "marks.json" if persist else None
        calibration_file = user_data_dir() / "calibration.json" if persist else None
        session = SessionState(
            data_dir,
            marks_file,
            parent=self,
            calibration=load_calibration(config, calibration_file),
            calibration_file=calibration_file,
        )
        camera = CameraController(config, session, parent=self)
        stage = StageController(config, session, parent=self)
        kwargs = {"factory": factory} if factory is not None else {}
        connection = ConnectionController(config, camera, stage, parent=self, **kwargs)
        scan = ScanController(config, session, camera, stage, connection, parent=self)
        live = LiveController(config, session, camera, stage, scan, parent=self)
        calibration = CalibrationController(config, session, scan, connection, parent=self)
        self.context = AppContext(
            config, session, camera, stage, connection, live, scan, calibration
        )

        for panel in (
            self.ui.devicesPanel,
            self.ui.cameraPanel,
            self.ui.stagePanel,
            self.ui.scanPanel,
        ):
            panel.apply_config(config)
        camera.bind_panel(self.ui.cameraPanel)
        stage.bind_panel(self.ui.stagePanel)
        scan.bind_panel(self.ui.scanPanel)
        connection.device_state_changed.connect(self.ui.devicesPanel.set_device_state)
        connection.state_changed.connect(self._on_connection_state)
        connection.message.connect(self._show_message)
        stage.message.connect(self._show_message)
        scan.message.connect(self._show_message)
        session.message.connect(self._show_message)
        session.analysis_requested.connect(self._on_analysis_requested)
        scan.scan_finished.connect(self._on_scan_finished)
        camera.error.connect(lambda text: self._show_message("error", text))
        camera.auto_exposure_finished.connect(self._on_auto_exposure_finished)

        self._setup_docks()
        self._build_tabs()
        self._build_status_bar()
        self.ui.actionConnect.triggered.connect(self._on_connect)
        self.ui.actionDisconnect.triggered.connect(connection.disconnect_devices)
        self.ui.actionSimulation.toggled.connect(lambda on: setattr(connection, "simulate", on))
        self.ui.actionDataFolder.triggered.connect(self._choose_data_dir)
        self.ui.actionPresetLoad.triggered.connect(self._load_preset)
        self.ui.actionPresetSave.triggered.connect(self._save_preset)
        session.data_dir_changed.connect(self._on_data_dir_changed)
        self.ui.actionSimulation.setChecked(simulate)
        connection.simulate = simulate
        self._on_connection_state("disconnected")

        self._persist = persist
        if persist:
            self._restore_layout()

        self._disk_timer = QTimer(self)
        self._disk_timer.timeout.connect(self._update_disk_label)
        self._disk_timer.start(5000)
        self._update_disk_label()

    # ---- docks ---------------------------------------------------------------------------
    def _setup_docks(self) -> None:
        """Side columns never scroll horizontally: their minimum width follows the content."""
        ui = self.ui
        for dock, scroll, action in (
            (ui.dockControls, ui.scrollControls, ui.actionToggleControls),
            (ui.dockScan, ui.scrollScan, ui.actionToggleScan),
        ):
            width = lock_vertical_scroll(scroll)
            dock.setMinimumWidth(width + 2)
            action.toggled.connect(dock.setVisible)
            dock.visibilityChanged.connect(action.setChecked)
        self.resizeDocks(
            [ui.dockControls, ui.dockScan],
            [max(370, ui.dockControls.minimumWidth()), max(340, ui.dockScan.minimumWidth())],
            Qt.Orientation.Horizontal,
        )

    def _restore_layout(self) -> None:
        settings = QSettings("oct-ui", "oct-ui")
        geometry, state = settings.value("window/geometry"), settings.value("window/state")
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)

    def _save_layout(self) -> None:
        settings = QSettings("oct-ui", "oct-ui")
        settings.setValue("window/geometry", self.saveGeometry())
        settings.setValue("window/state", self.saveState())

    # ---- construction --------------------------------------------------------------------
    def _build_tabs(self) -> None:
        self.tabs: dict[str, TabBase] = {}
        tab_widget = self.ui.tabWidget
        for tab_class in TabRegistry.tabs():
            tab = tab_class(self.context)
            self.tabs[tab_class.tab_id] = tab
            tab_widget.addTab(tab, self.config.text(tab_class.title_key))
        tab_widget.currentChanged.connect(self._on_tab_changed)
        self._active_tab: TabBase | None = tab_widget.currentWidget()  # type: ignore[assignment]
        if self._active_tab is not None:
            self._active_tab.on_activated()

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self._label_fps = QLabel()
        self._label_missed = QLabel()
        self._label_stage = QLabel()
        self._label_disk = QLabel()
        for label in (self._label_fps, self._label_missed, self._label_stage, self._label_disk):
            bar.addPermanentWidget(label)
        self.context.camera.stats_updated.connect(self._on_stats)
        self.context.stage.status_updated.connect(self._on_stage_status)
        self.context.camera.attached_changed.connect(lambda on: None if on else self._on_stats({}))
        self.context.stage.attached_changed.connect(
            lambda on: None if on else self._on_stage_status(None)
        )
        self._on_stats({})
        self._on_stage_status(None)

    # ---- slots ---------------------------------------------------------------------------
    def _on_tab_changed(self, index: int) -> None:
        if self._active_tab is not None:
            self._active_tab.on_deactivated()
        self._active_tab = self.ui.tabWidget.widget(index)  # type: ignore[assignment]
        if self._active_tab is not None:
            self._active_tab.on_activated()

    def _on_connect(self) -> None:
        self.context.connection.connect_devices(self.ui.actionSimulation.isChecked())

    def _on_connection_state(self, state: str) -> None:
        connected = state in ("connecting", "connected")
        self.ui.actionConnect.setEnabled(not connected)
        self.ui.actionDisconnect.setEnabled(state in ("connected", "error"))
        self.ui.actionSimulation.setEnabled(not connected)

    def _show_message(self, level: str, text: str) -> None:
        self.statusBar().showMessage(text, _MESSAGE_MS)
        {"error": _log.error, "warning": _log.warning}.get(level, _log.info)(text)

    def _on_scan_finished(self, measurement: Measurement) -> None:
        """Show the result of a completed scan in the tab of its mode."""
        if measurement.aborted:
            return
        tab = self.tabs.get("a_scan" if measurement.settings.mode is ScanMode.A_SCAN else "b_scan")
        if tab is not None:
            self.ui.tabWidget.setCurrentWidget(tab)

    def _on_analysis_requested(self, _measurement: Measurement) -> None:
        tab = self.tabs.get("analysis")
        if tab is not None:
            self.ui.tabWidget.setCurrentWidget(tab)

    def _on_auto_exposure_finished(self, exposure_ms: float, converged: bool) -> None:
        key = "auto_exposure_done" if converged else "auto_exposure_failed"
        self._show_message(
            "info" if converged else "warning", self.config.message(key, exposure=exposure_ms)
        )

    def _on_stats(self, stats: dict) -> None:
        cfg = self.config
        fps = stats.get("fps")
        self._label_fps.setText(
            cfg.text("main_window.status_fps", v=fps)
            if fps is not None
            else cfg.text("main_window.status_fps_none")
        )
        self._label_missed.setText(
            cfg.text(
                "main_window.status_missed",
                missed=stats.get("frames_missed", 0),
                dropped=stats.get("frames_dropped", 0),
            )
        )

    def _on_stage_status(self, status) -> None:
        cfg = self.config
        if status is None:
            text = cfg.text("states.disconnected")
        elif status.is_homing:
            text = cfg.text("stage_panel.state_homing")
        elif not status.is_homed:
            text = cfg.text("stage_panel.state_unhomed")
        elif status.is_moving:
            text = cfg.text("stage_panel.state_moving")
        else:
            text = cfg.text("stage_panel.state_ready")
        self._label_stage.setText(cfg.text("main_window.status_stage", state=text))

    def _update_disk_label(self) -> None:
        path = self.context.session.data_dir
        while not path.exists() and path != path.parent:
            path = path.parent
        try:
            free_gb = shutil.disk_usage(path).free / 1e9
            text = self.config.text("main_window.status_disk", v=free_gb)
        except OSError:
            text = self.config.text("main_window.status_disk_none")
        self._label_disk.setText(text)

    def _choose_data_dir(self) -> None:
        current = str(self.context.session.data_dir)
        chosen = QFileDialog.getExistingDirectory(
            self, self.config.text("main_window.choose_data_dir"), current
        )
        if chosen:
            self.context.session.set_data_dir(Path(chosen))

    def _load_preset(self) -> None:
        cfg = self.config
        path, _ = QFileDialog.getOpenFileName(
            self,
            cfg.text("main_window.choose_preset_load"),
            str(self.context.session.data_dir),
            cfg.text("main_window.file_filter_json"),
        )
        if path:
            self.load_preset(Path(path))

    def _save_preset(self) -> None:
        cfg = self.config
        path, _ = QFileDialog.getSaveFileName(
            self,
            cfg.text("main_window.choose_preset_save"),
            str(self.context.session.data_dir / "preset.json"),
            cfg.text("main_window.file_filter_json"),
        )
        if path:
            self.save_preset(Path(path))

    def load_preset(self, path: Path) -> bool:
        try:
            self.context.scan.load_preset(path)
        except (OSError, ValueError, KeyError) as exc:
            self._show_message("error", self.config.message("preset_failed", detail=str(exc)))
            return False
        self._show_message("info", self.config.message("preset_loaded", path=str(path)))
        return True

    def save_preset(self, path: Path) -> bool:
        try:
            self.context.scan.save_preset(path)
        except OSError as exc:
            self._show_message("error", self.config.message("preset_failed", detail=str(exc)))
            return False
        self._show_message("info", self.config.message("preset_saved", path=str(path)))
        return True

    def _on_data_dir_changed(self, path: Path) -> None:
        self._update_disk_label()
        self._show_message("info", self.config.message("data_dir_set", path=str(path)))

    # ---- shutdown ------------------------------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._disk_timer.stop()
        if self._persist:
            self._save_layout()
        self.context.scan.shutdown()
        self.context.connection.shutdown()
        super().closeEvent(event)
