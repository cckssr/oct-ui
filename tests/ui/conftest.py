from __future__ import annotations

import pytest

from oct_ui.infrastructure.config import load_config
from oct_ui.ui.windows.main_window import MainWindow

FAST_SIM = {"simulation": {"home_duration_s": 0.15, "accel_um_s2": 40_000.0}}


@pytest.fixture
def config():
    return load_config(overrides=FAST_SIM)


@pytest.fixture
def window(qtbot, config):
    win = MainWindow(config, simulate=True, persist=False)
    qtbot.addWidget(win)
    win.show()
    yield win
    win.close()


@pytest.fixture
def connected(qtbot, window):
    """Main window with the simulated devices connected and the first frame displayed."""
    ctx = window.context
    with qtbot.waitSignal(ctx.camera.frame_ready, timeout=10_000):
        window.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: ctx.connection.state == "connected", timeout=5000)
    qtbot.waitUntil(lambda: ctx.stage.status is not None, timeout=5000)
    return window
