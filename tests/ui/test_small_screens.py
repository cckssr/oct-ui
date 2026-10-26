"""The window stays usable on small screens: 1280x800 with both docks, 1024 wide with the right
dock collapsed. Side columns never scroll horizontally."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea


def _side_scrolls(window) -> list[QScrollArea]:
    ui, a_scan = window.ui, window.tabs["a_scan"].ui
    return [ui.scrollControls, ui.scrollScan, a_scan.scrollSide]


def _assert_no_horizontal_scrolling(window) -> None:
    for scroll in _side_scrolls(window):
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert not scroll.horizontalScrollBar().isVisible()
        # nothing is clipped: the viewport is at least as wide as the content needs
        assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width()
    calibration = window.tabs["calibration"].ui.scrollCalibration
    assert calibration.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert not calibration.horizontalScrollBar().isVisible()


def test_minimum_width_fits_1280_with_both_docks(qtbot, window):
    assert window.ui.dockControls.isVisible() and window.ui.dockScan.isVisible()
    assert window.minimumSizeHint().width() <= 1280
    window.resize(1280, 800)
    qtbot.wait(50)
    assert window.width() == 1280
    _assert_no_horizontal_scrolling(window)
    for dock in (window.ui.dockControls, window.ui.dockScan):
        assert dock.width() >= dock.minimumWidth()


def test_minimum_width_fits_1024_with_the_right_dock_hidden(qtbot, window):
    window.ui.actionToggleScan.setChecked(False)
    qtbot.wait(50)
    assert not window.ui.dockScan.isVisible()
    assert window.minimumSizeHint().width() <= 1024
    window.resize(1024, 768)
    qtbot.wait(50)
    assert window.width() == 1024
    _assert_no_horizontal_scrolling(window)


def test_every_tab_is_narrow_enough_for_the_small_screen(qtbot, window):
    window.resize(1280, 800)
    for index, (tab_id, tab) in enumerate(window.tabs.items()):
        window.ui.tabWidget.setCurrentIndex(index)
        qtbot.wait(20)
        assert tab.minimumSizeHint().width() <= 640, tab_id
        assert window.minimumSizeHint().width() <= 1280, tab_id
    _assert_no_horizontal_scrolling(window)


def test_a_scan_analysis_column_has_a_sensible_minimum(window):
    scroll = window.tabs["a_scan"].ui.scrollSide
    assert 200 <= scroll.minimumWidth() <= 400
    assert scroll.verticalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff
