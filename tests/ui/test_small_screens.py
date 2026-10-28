"""The window stays usable on small screens: WIDE_W with both docks, NARROW_W with the right dock
collapsed. Side columns never scroll horizontally."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea

WIDE_W = 1400  # both docks visible
NARROW_W = 1100  # right dock collapsed
TAB_MAX_W = 700  # widest minimum of a central tab


def _side_scrolls(window) -> list[QScrollArea]:
    ui, a_scan = window.ui, window.tabs["a_scan"].view.ui
    return [
        ui.scrollControls,
        ui.scrollScan,
        a_scan.scrollSide,
        window.tabs["analysis"].ui.scrollSide,
    ]


def _assert_no_horizontal_scrolling(window) -> None:
    for scroll in _side_scrolls(window):
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert not scroll.horizontalScrollBar().isVisible()
        # nothing is clipped: the viewport is at least as wide as the content needs
        assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width()
    calibration = window.tabs["calibration"].ui.scrollCalibration
    assert calibration.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert not calibration.horizontalScrollBar().isVisible()


def test_minimum_width_fits_the_wide_screen_with_both_docks(qtbot, window):
    assert window.ui.dockControls.isVisible() and window.ui.dockScan.isVisible()
    assert window.minimumSizeHint().width() <= WIDE_W
    window.resize(WIDE_W, 800)
    qtbot.wait(50)
    assert window.width() == WIDE_W
    _assert_no_horizontal_scrolling(window)
    for dock in (window.ui.dockControls, window.ui.dockScan):
        assert dock.width() >= dock.minimumWidth()


def test_minimum_width_fits_the_narrow_screen_with_the_right_dock_hidden(qtbot, window):
    window.ui.actionToggleScan.setChecked(False)
    qtbot.wait(50)
    assert not window.ui.dockScan.isVisible()
    assert window.minimumSizeHint().width() <= NARROW_W
    window.resize(NARROW_W, 768)
    qtbot.wait(50)
    assert window.width() == NARROW_W
    _assert_no_horizontal_scrolling(window)


def test_every_tab_is_narrow_enough_for_the_small_screen(qtbot, window):
    window.resize(WIDE_W, 800)
    for index, (tab_id, tab) in enumerate(window.tabs.items()):
        window.ui.tabWidget.setCurrentIndex(index)
        qtbot.wait(20)
        assert tab.minimumSizeHint().width() <= TAB_MAX_W, tab_id
        assert window.minimumSizeHint().width() <= WIDE_W, tab_id
    _assert_no_horizontal_scrolling(window)


def test_a_scan_analysis_column_has_a_sensible_minimum(window):
    scroll = window.tabs["a_scan"].view.ui.scrollSide
    assert 200 <= scroll.minimumWidth() <= 400
    assert scroll.verticalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def _show_analysis(qtbot, window, width: int, height: int):
    window.resize(width, height)
    window.ui.tabWidget.setCurrentWidget(window.tabs["analysis"])
    qtbot.wait(80)
    assert (window.width(), window.height()) == (width, height)
    return window.tabs["analysis"]


def _check_review_layout(tab) -> None:
    ui = tab.ui
    # compact top row: button and file name on one line, no taller than a normal button row
    assert ui.buttonOpen.height() <= 40 and ui.valueFile.height() <= 40
    assert ui.valueFile.y() < ui.buttonOpen.y() + ui.buttonOpen.height()  # same row
    top_row = ui.stackedResult.y() - ui.buttonOpen.y()
    assert top_row <= 60, top_row
    # the result area gets the remaining space
    assert ui.stackedResult.height() >= 0.85 * tab.height()
    assert ui.stackedResult.width() >= 250  # the side column keeps to its own minimum
    assert ui.stackedResult.width() >= 0.45 * tab.width()
    # the side column scrolls vertically only and nothing is clipped horizontally
    scroll = ui.scrollSide
    assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert not scroll.horizontalScrollBar().isVisible()
    assert scroll.widget().minimumSizeHint().width() <= scroll.viewport().width()


def test_review_tab_layout_on_the_wide_screen(qtbot, window):
    tab = _show_analysis(qtbot, window, WIDE_W, 800)
    _check_review_layout(tab)
    # every group of the side column is reachable: visible or by scrolling
    ui = tab.ui
    for group in (ui.groupInfo, ui.groupReprocess, ui.groupExport):
        assert group.isVisibleTo(tab)
    assert ui.scrollSide.widget().sizeHint().height() > 0


def test_review_tab_layout_on_the_narrow_screen_with_the_right_dock_hidden(qtbot, window):
    window.ui.actionToggleScan.setChecked(False)
    qtbot.wait(50)
    tab = _show_analysis(qtbot, window, NARROW_W, 768)
    _check_review_layout(tab)
    assert tab.ui.stackedResult.width() >= 0.5 * tab.width()
    assert tab.ui.scrollSide.verticalScrollBarPolicy() != Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_review_tab_elides_long_paths_in_the_middle(qtbot, window):
    window.ui.actionToggleScan.setChecked(False)
    qtbot.wait(50)
    tab = _show_analysis(qtbot, window, NARROW_W, 768)
    label = tab.ui.valueFile
    long_path = (
        "/Users/student/OCT-UI-Daten/" + "sehr_langer_ordnername/" * 6 + "messung_2026-10-26.h5"
    )
    label.setText(long_path)
    qtbot.wait(30)
    shown = label.elided_text()
    assert "…" in shown and shown.startswith("/Users") and shown.endswith("messung_2026-10-26.h5")
    assert label.fontMetrics().horizontalAdvance(shown) <= label.contentsRect().width()
    assert label.toolTip() == long_path and label.text() == long_path  # the full path stays
    assert label.minimumSizeHint().width() < 100  # a long path never widens the window
    assert window.minimumSizeHint().width() <= NARROW_W
    label.setText("kurz.h5")
    assert label.elided_text() == "kurz.h5"


def test_review_info_group_is_collapsible(qtbot, window):
    tab = _show_analysis(qtbot, window, WIDE_W, 800)
    ui = tab.ui
    assert ui.textInfo.isVisible()
    ui.groupInfo.setChecked(False)
    assert not ui.textInfo.isVisible()
    ui.groupInfo.setChecked(True)
    assert ui.textInfo.isVisible()
