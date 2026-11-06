"""The application starts maximized (configurable); F11 and the toolbar action toggle fullscreen."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from oct_ui.infrastructure.config import load_config
from oct_ui.main import parse_args
from oct_ui.ui.windows.main_window import WINDOW_MODES, MainWindow


@pytest.fixture
def fresh(qtbot, config):
    win = MainWindow(config, simulate=True, persist=False)
    qtbot.addWidget(win)
    yield win
    win.close()


def test_the_default_start_mode_is_maximized():
    assert load_config().get("application.window_mode") == "maximized"
    assert WINDOW_MODES[0] == "maximized"


@pytest.mark.parametrize(
    ("mode", "fullscreen", "maximized"),
    [("fullscreen", True, False), ("maximized", False, True), ("normal", False, False)],
)
def test_show_initial_applies_the_mode(qtbot, fresh, mode, fullscreen, maximized):
    fresh.show_initial(mode)
    # macOS enters full screen asynchronously
    qtbot.waitUntil(lambda: fresh.isFullScreen() is fullscreen, timeout=5000)
    assert fresh.isFullScreen() is fullscreen
    assert fresh.isMaximized() is maximized
    assert fresh.ui.actionFullScreen.isChecked() is fullscreen


def test_an_unknown_mode_falls_back_to_maximized(fresh):
    fresh.show_initial("kiosk")
    assert fresh.isMaximized() and not fresh.isFullScreen()


def test_f11_and_the_action_toggle_fullscreen(qtbot, fresh):
    fresh.show_initial("normal")
    QTest.keyClick(fresh.ui.tabWidget, Qt.Key.Key_F11)
    assert fresh.isFullScreen() and fresh.ui.actionFullScreen.isChecked()
    fresh.ui.actionFullScreen.trigger()  # checkable: unchecks and leaves full screen
    assert not fresh.isFullScreen() and not fresh.ui.actionFullScreen.isChecked()
    QTest.keyClick(fresh.ui.tabWidget, Qt.Key.Key_F11)
    QTest.keyClick(fresh.ui.tabWidget, Qt.Key.Key_F11)
    assert not fresh.isFullScreen()


def test_leaving_fullscreen_returns_to_a_maximized_window(fresh):
    fresh.show_initial("maximized")
    fresh.toggle_fullscreen()
    assert fresh.isFullScreen()
    fresh.toggle_fullscreen()
    assert fresh.isMaximized() and not fresh.isFullScreen()


def test_the_window_mode_can_be_set_on_the_command_line():
    args, _qt = parse_args(["--window-mode", "maximized", "--simulate"])
    assert args.window_mode == "maximized" and args.simulate
    assert parse_args([])[0].window_mode is None
