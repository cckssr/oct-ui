"""Owns the main window and rebuilds it when the user switches the profile."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QApplication

from oct_ui.infrastructure.config import load_config
from oct_ui.infrastructure.logging import get_logger
from oct_ui.ui.windows.main_window import MainWindow

_log = get_logger("launcher")


class Launcher(QObject):
    """Creates the main window for a profile and swaps it for another one on request.

    A switch closes the old window (which stops the scan engine and releases the devices),
    builds the new one from ``load_config(profile=...)`` and reconnects the devices if they
    were connected. The window state (full screen, maximised) is kept.
    """

    def __init__(
        self,
        profile: str | None = None,
        window_mode: str | None = None,
        simulate: bool = False,
        persist: bool = True,
        overrides: dict[str, Any] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._profile = profile
        self._window_mode = window_mode
        self._simulate = simulate
        self._persist = persist
        self._overrides = overrides
        self.window: MainWindow | None = None

    def start(self) -> MainWindow:
        return self._open(self._profile, self._window_mode, self._simulate, reconnect=False)

    def _open(
        self, profile: str | None, window_mode: str | None, simulate: bool, reconnect: bool
    ) -> MainWindow:
        config = load_config(profile=profile, overrides=self._overrides)
        window = MainWindow(config, simulate=simulate, persist=self._persist)
        window.setWindowTitle(
            f"{config.text('main_window.window_title')} {config.get('application.version', '')}"
        )
        window.profile_switch_requested.connect(self._on_switch_requested)
        window.show_initial(window_mode or config.get("application.window_mode", "fullscreen"))
        self.window = window
        _log.info("profile %s (simulate=%s)", config.profile, simulate)
        if reconnect:
            window.context.connection.connect_devices(simulate)
        return window

    def _on_switch_requested(self, profile: str) -> None:
        # not inside the slot of the window that is about to be destroyed
        QTimer.singleShot(0, lambda: self.switch_to(profile))

    def switch_to(self, profile: str) -> MainWindow | None:
        old = self.window
        if old is None or old.config.profile == profile:
            return old
        if old.context.scan.is_busy:
            return old
        simulate = old.ui.actionSimulation.isChecked()
        reconnect = old.context.connection.state in ("connecting", "connected")
        mode = (
            "fullscreen" if old.isFullScreen() else "maximized" if old.isMaximized() else "normal"
        )
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)  # closing the old window must not quit
        try:
            old.close()  # saves the layout, stops the scan engine, releases the devices
            old.deleteLater()
            return self._open(profile, mode, simulate, reconnect)
        finally:
            if app is not None:
                app.setQuitOnLastWindowClosed(True)
