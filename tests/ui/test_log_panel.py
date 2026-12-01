from __future__ import annotations

import logging

from oct_ui.infrastructure.logging import get_logger


def _log_text(window) -> str:
    return window.ui.editLog.toPlainText()


def test_log_records_appear_in_the_log_panel(window, qtbot):
    get_logger("test").warning("camera worker failed: boom")
    qtbot.waitUntil(lambda: "camera worker failed: boom" in _log_text(window))
    assert "WARNING" in _log_text(window)


def test_a_traceback_is_reduced_to_its_first_line(window, qtbot):
    try:
        raise ValueError("inner")
    except ValueError:
        get_logger("test").error("outer failure", exc_info=True)
    qtbot.waitUntil(lambda: "outer failure" in _log_text(window))
    assert "Traceback" not in _log_text(window)


def test_records_below_the_level_are_not_shown(window, qtbot):
    get_logger("test").debug("hidden detail")
    get_logger("test").error("visible error")
    qtbot.waitUntil(lambda: "visible error" in _log_text(window))
    assert "hidden detail" not in _log_text(window)


def test_the_toolbar_action_toggles_the_log_dock(window):
    window.show()
    assert window.ui.dockLog.isVisible() and window.ui.actionToggleLog.isChecked()
    window.ui.actionToggleLog.setChecked(False)
    assert not window.ui.dockLog.isVisible()
    window.ui.dockLog.close()
    assert not window.ui.actionToggleLog.isChecked()


def test_closing_the_window_detaches_the_log_handler(window):
    logger = get_logger()
    count = len(logger.handlers)
    window.close()
    assert len(logger.handlers) == count - 1
    assert all(not isinstance(h, logging.NullHandler) for h in logger.handlers)
