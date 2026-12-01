"""Main window: toolbar, device/camera/stage dock, tab registry, status bar."""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QLabel, QMainWindow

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
from oct_ui.ui.controllers.scan_controller import IDLE, ScanController
from oct_ui.ui.controllers.shortcut_controller import ShortcutController
from oct_ui.ui.controllers.stage_controller import StageController
from oct_ui.ui.i18n import apply_strings
from oct_ui.ui.log_panel import LogPanel
from oct_ui.ui.plot_colors import PlotColors, set_plot_colors
from oct_ui.ui.profile import apply_profile, next_profile
from oct_ui.ui.session_state import SessionState
from oct_ui.ui.shortcuts import key_hint, native_text, shortcut_rows, with_digit
from oct_ui.ui.tabs import TabBase, TabRegistry
from oct_ui.ui.widgets.shortcuts_dialog import ShortcutsDialog
from oct_ui.ui.widgets.vscroll import lock_vertical_scroll

_log = get_logger("main_window")
_MESSAGE_MS = 6000
WINDOW_MODES = ("maximized", "fullscreen", "normal")  # the first is the fallback

# Tooltips get the key appended: widget / action name -> config entries of the ``shortcuts``
# section (one hint per entry, joined with " / ") or, for ranges, the id of an overview row.
_HINT_ENTRIES = {
    "buttonStop": ("stop",),
    "buttonAbort": ("stop",),
    "buttonFringeAbort": ("stop",),
    "buttonHome": ("home",),
    "spinTarget": ("goto_target",),
    "buttonJogMinus": ("jog_minus",),
    "buttonJogPlus": ("jog_plus",),
    "buttonJogContMinus": ("move_continuous_minus",),
    "buttonJogContPlus": ("move_continuous_plus",),
    "editMarkName": ("set_mark",),
    "spinExposure": ("exposure_up", "exposure_down", "exposure_double", "exposure_half"),
    "buttonAutoExposure": ("auto_exposure",),
    "buttonOpen": ("open_measurement",),
    "actionPresetSave": ("save_preset",),
    "actionToggleControls": ("toggle_left_dock",),
    "actionToggleScan": ("toggle_right_dock",),
    "actionFullScreen": ("toggle_fullscreen",),
    "actionShortcutHelp": ("help",),
}
_HINT_ROWS = {"listMarks": "goto_mark"}


class MainWindow(QMainWindow):
    profile_switch_requested = Signal(str)  # profile name; the launcher rebuilds the window

    def __init__(
        self,
        config: AppConfig,
        simulate: bool = False,
        factory: DeviceFactory | None = None,
        persist: bool = True,
    ) -> None:
        super().__init__()
        self.config = config
        set_plot_colors(PlotColors.from_config(config))  # before the plots are built
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        apply_strings(self, config.section("ui").get("main_window", {}))
        self._was_maximized = False  # state to return to when leaving full screen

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
        self.ui.devicesPanel.connect_requested.connect(connection.connect_device)
        self.ui.devicesPanel.disconnect_requested.connect(connection.disconnect_device)
        scan.state_changed.connect(lambda state: self.ui.devicesPanel.set_locked(state != IDLE))
        stage.travel_changed.connect(self.ui.stagePanel.set_travel_range)
        stage.travel_changed.connect(self.ui.scanPanel.set_travel_range)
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
        self._setup_log_panel()
        self._build_tabs()
        apply_profile(self)
        self._build_status_bar()
        self._shortcut_dialog: ShortcutsDialog | None = None
        self.shortcuts = ShortcutController(config, self.context, self, parent=self)
        self._annotate_shortcuts()
        self.ui.actionConnect.triggered.connect(self._on_connect)
        self.ui.actionDisconnect.triggered.connect(connection.disconnect_devices)
        self.ui.actionSimulation.toggled.connect(lambda on: setattr(connection, "simulate", on))
        self.ui.actionDataFolder.triggered.connect(self._choose_data_dir)
        self.ui.actionPresetLoad.triggered.connect(self._load_preset)
        self.ui.actionPresetSave.triggered.connect(self._save_preset)
        self.ui.actionShortcutHelp.triggered.connect(self.toggle_shortcut_help)
        self.ui.actionFullScreen.triggered.connect(self.set_fullscreen)
        self.ui.actionSwitchProfile.triggered.connect(self.request_profile_switch)
        scan.state_changed.connect(lambda _state: self._update_profile_action())
        self._update_profile_action()
        session.data_dir_changed.connect(self._on_data_dir_changed)
        self.ui.actionSimulation.setChecked(simulate)
        connection.simulate = simulate
        self._on_connection_state("disconnected")

        self._persist = persist
        if persist:
            self._restore_layout()
        self.shortcuts.install()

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

    def _setup_log_panel(self) -> None:
        """Bottom dock that mirrors the application log, toggled from the toolbar."""
        ui, cfg = self.ui, self.config.section("log_panel")
        self._log_panel = LogPanel(
            ui.editLog,
            level=cfg.get("level", "info"),
            max_lines=int(cfg.get("max_lines", 2000)),
            warning_color=cfg.get("warning_color", "#c98a00"),
            error_color=cfg.get("error_color", "#d64545"),
            parent=self,
        )
        ui.actionToggleLog.toggled.connect(ui.dockLog.setVisible)
        ui.dockLog.visibilityChanged.connect(ui.actionToggleLog.setChecked)
        self.resizeDocks([ui.dockLog], [110], Qt.Orientation.Vertical)

    def _layout_key(self, name: str) -> str:
        """Each profile keeps its own layout; the default profile uses the original keys."""
        profile = self.config.profile
        return f"window/{name}" if profile == "expert" else f"window/{profile}/{name}"

    def _restore_layout(self) -> None:
        settings = QSettings("oct-ui", "oct-ui")
        geometry = settings.value(self._layout_key("geometry"))
        state = settings.value(self._layout_key("state"))
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state)

    def _save_layout(self) -> None:
        settings = QSettings("oct-ui", "oct-ui")
        settings.setValue(self._layout_key("geometry"), self.saveGeometry())
        settings.setValue(self._layout_key("state"), self.saveState())

    # ---- keyboard shortcuts (called by the ShortcutController) ----------------------------
    def _annotate_shortcuts(self) -> None:
        """Append the shortcut to the tooltips of everything that has one."""
        cfg = self.config
        rows = {r.id: r.native() for r in shortcut_rows(cfg, self.ui.tabWidget.count())}
        hints = {name: key_hint(cfg, *ids) for name, ids in _HINT_ENTRIES.items()}
        hints.update({name: f" ({rows[row]})" for name, row in _HINT_ROWS.items() if row in rows})
        hints["buttonStart"] = key_hint(cfg, "start_scan")
        roots = (
            self.ui.cameraPanel,
            self.ui.stagePanel,
            self.ui.scanPanel,
            *(self.tabs[t] for t in ("live", "analysis") if t in self.tabs),
            self,
        )  # a name like spinExposure exists in several forms: the first root wins
        for name, hint in hints.items():
            if not hint:
                continue
            target = next((t for r in roots if (t := r.findChild(QObject, name)) is not None), None)
            if target is None:
                continue
            tip = target.toolTip()  # type: ignore[attr-defined]
            if not tip and isinstance(target, (QAbstractButton, QAction)):
                tip = target.text()
            target.setToolTip(f"{tip}{hint}" if tip else hint.strip(" ()"))  # type: ignore[attr-defined]
        self.ui.scanPanel.set_key_hint(hints.get("buttonStart", ""))
        modifier = cfg.get("shortcuts.tab_modifier", "Ctrl")
        for i in range(self.ui.tabWidget.count()):
            if i < 9:
                tab_key = native_text(with_digit(modifier, i + 1))
                self.ui.tabWidget.setTabToolTip(i, f"{self.ui.tabWidget.tabText(i)} ({tab_key})")

    def select_tab(self, index: int) -> None:
        if 0 <= index < self.ui.tabWidget.count():
            self.ui.tabWidget.setCurrentIndex(index)

    def toggle_dock(self, which: str) -> None:
        action = self.ui.actionToggleControls if which == "left" else self.ui.actionToggleScan
        action.setChecked(not action.isChecked())

    def open_measurement(self) -> None:
        tab = self.tabs.get("analysis")
        if tab is not None:
            self.ui.tabWidget.setCurrentWidget(tab)
            tab.prompt_open()  # type: ignore[attr-defined]

    def save_preset_dialog(self) -> None:
        self._save_preset()

    def focus_stage_target(self) -> None:
        self.ui.actionToggleControls.setChecked(True)  # the stage panel lives in this dock
        self.ui.stagePanel.focus_target()

    def focus_mark_name(self) -> None:
        self.ui.actionToggleControls.setChecked(True)
        self.ui.stagePanel.focus_mark_name()

    def show_initial(self, mode: str) -> None:
        """Show the window in ``mode`` (``fullscreen``, ``maximized`` or ``normal``: the saved
        geometry). The saved layout may remember another state, so the mode always wins."""
        if mode not in WINDOW_MODES:
            _log.warning("unknown window mode %r, using %r", mode, WINDOW_MODES[0])
            mode = WINDOW_MODES[0]
        if mode == "fullscreen":
            self.showFullScreen()
        elif mode == "maximized":
            self.showMaximized()
        else:
            self.show()
        self.ui.actionFullScreen.setChecked(self.isFullScreen())

    def set_fullscreen(self, on: bool) -> None:
        if on == self.isFullScreen():
            return
        if on:
            self._was_maximized = self.isMaximized()
            self.showFullScreen()
        elif self._was_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.ui.actionFullScreen.setChecked(self.isFullScreen())

    def toggle_fullscreen(self) -> None:
        """F11: switch between full screen and the window."""
        self.set_fullscreen(not self.isFullScreen())

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:  # also when the OS changes it
            self.ui.actionFullScreen.setChecked(self.isFullScreen())

    # ---- profiles ------------------------------------------------------------------------
    def _other_profile(self) -> str:
        return next_profile(self.config.profile, self.config.profile_names)

    def _update_profile_action(self) -> None:
        """The switch action names the profile it leads to; it waits while a job runs."""
        cfg, action = self.config, self.ui.actionSwitchProfile
        target = self._other_profile()
        action.setVisible(target != cfg.profile)
        action.setEnabled(not self.context.scan.is_busy)
        action.setToolTip(
            cfg.text(
                "main_window.switch_tooltip_format",
                name=cfg.text(f"main_window.switch_to_{target}"),
            )
        )

    def request_profile_switch(self) -> None:
        """Ask the launcher to rebuild the window with the other profile."""
        if self.context.scan.is_busy:
            self._show_message("warning", self.config.message("profile_switch_busy"))
            return
        target = self._other_profile()
        if target != self.config.profile:
            self.profile_switch_requested.emit(target)

    def toggle_shortcut_help(self) -> None:
        """F1: show the overview of the shortcuts, or hide it again."""
        if self._shortcut_dialog is None:
            self._shortcut_dialog = ShortcutsDialog(self.config, self.ui.tabWidget.count(), self)
        dialog = self._shortcut_dialog
        if dialog.isVisible():
            dialog.close()
        else:
            dialog.show()
            dialog.raise_()

    # ---- construction --------------------------------------------------------------------
    def _build_tabs(self) -> None:
        self.tabs: dict[str, TabBase] = {}
        tab_widget = self.ui.tabWidget
        hidden = set(self.config.hidden_tabs())
        for tab_class in TabRegistry.tabs():
            if tab_class.tab_id in hidden:
                continue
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
        states = self.context.connection.device_states.values()
        self.ui.actionConnect.setEnabled(any(s in ("disconnected", "error") for s in states))
        self.ui.actionDisconnect.setEnabled(any(s in ("connected", "error") for s in states))
        self.ui.actionSimulation.setEnabled(state not in ("connecting", "connected"))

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
        self._log_panel.detach()
        self.shortcuts.uninstall()
        self._disk_timer.stop()
        if self._persist:
            self._save_layout()
        self.context.scan.shutdown()
        self.context.connection.shutdown()
        super().closeEvent(event)
