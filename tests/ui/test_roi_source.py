"""Marking an ROI in the live view and using it (or the whole image) as scan source."""

from __future__ import annotations

import numpy as np
import pytest
from ui_helpers import home

from oct_ui.core.models import Roi, ScanMode, ScanSource
from oct_ui.infrastructure.config import load_config

SIM = {
    "simulation": {"home_duration_s": 0.15, "accel_um_s2": 1e6},
    "stage": {"max_velocity_um_s": 100_000.0},
    "scan": {"positioning_velocity_um_s": 100_000.0},
}
SURFACE_UM = 12_000.0


@pytest.fixture
def config():
    return load_config(overrides=SIM)


@pytest.fixture
def ready(qtbot, connected, tmp_path):
    ctx = connected.context
    ctx.session.set_data_dir(tmp_path)
    home(qtbot, ctx)
    ctx.session.set_pixel((640, 512))
    ctx.stage.worker.set_velocity(100_000.0)
    return connected


def _select(combo, key):
    combo.setCurrentIndex(combo.findData(key))


def test_live_tab_roi_controls_are_visible_and_german(window):
    ui = window.tabs["live"].ui
    assert ui.labelRoi.text() == "ROI:"
    assert ui.checkSelectRoi.text() == "ROI zeichnen"
    assert ui.buttonRoiFull.text() == "Ganzes Bild"
    assert ui.buttonRoiClear.text() == "ROI löschen"
    assert "Keine ROI" in ui.valueRoi.text()
    assert not ui.buttonRoiClear.isEnabled()


def test_roi_buttons_set_show_and_clear_the_session_roi(qtbot, window):
    tab, session = window.tabs["live"], window.context.session
    ui = tab.ui
    ui.checkSelectRoi.setChecked(True)  # draws a default rectangle
    assert session.roi is not None and ui.buttonRoiClear.isEnabled()
    assert f"{session.roi.width} × {session.roi.height}" in ui.valueRoi.text()
    ui.buttonRoiFull.click()
    assert session.roi == Roi(0, 0, 1279, 1023)
    assert ui.checkSelectRoi.isChecked() and ui.cameraView._roi_item.isVisible()
    ui.buttonRoiClear.click()
    assert session.roi is None and not ui.checkSelectRoi.isChecked()
    assert not ui.cameraView._roi_item.isVisible() and "Keine ROI" in ui.valueRoi.text()


def test_scan_panel_source_labels_follow_the_mode(window):
    ui = window.ui.scanPanel.ui
    assert ui.labelSource.text() == "Signalquelle"
    _select(ui.comboMode, "a_scan")
    assert [ui.comboSource.itemText(i) for i in range(3)] == [
        "Pixel",
        "ROI (Mittelwert)",
        "Ganzes Bild (Mittelwert)",
    ]
    _select(ui.comboSource, "roi")
    _select(ui.comboMode, "b_scan")
    assert [ui.comboSource.itemText(i) for i in range(3)] == ["Streifen", "ROI", "Ganzes Bild"]
    assert ui.comboSource.currentData() == "roi"  # the choice survives the mode change


def test_roi_source_without_roi_blocks_the_start_and_says_how_to_fix_it(qtbot, ready):
    win, ctx = ready, ready.context
    ui = win.ui.scanPanel.ui
    _select(ui.comboSource, "roi")
    assert ctx.session.roi is None
    assert not ui.buttonStart.isEnabled()
    assert "ROI" in ui.valueSource.text() and "zeichnen" in ui.valueSource.text()
    ctx.session.set_roi(Roi(600, 480, 679, 543))
    assert ctx.scan.settings().source is ScanSource.ROI
    assert ctx.scan.settings().region == Roi(600, 480, 679, 543)
    assert ui.buttonStart.isEnabled()
    assert "80 × 64" in ui.valueSource.text()


def test_roi_b_scan_runs_and_the_b_scan_tab_describes_the_roi(qtbot, ready):
    win, ctx = ready, ready.context
    ui = win.ui.scanPanel.ui
    _select(ui.comboMode, "b_scan")
    _select(ui.comboSource, "roi")
    region = Roi(400, 450, 799, 573)
    ctx.session.set_roi(region)
    ui.spinStart.setValue(11_995.0)
    ui.spinEnd.setValue(12_005.0)
    ui.spinPrerun.setValue(4.0)
    ui.spinExposure.setValue(1.0)
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=40_000) as blocker:
        ui.buttonStart.click()
    m = blocker.args[0]
    assert not m.aborted and m.settings.mode is ScanMode.B_SCAN
    assert m.signals["lines"].shape[1] == region.width
    assert np.isfinite(m.processed["envelope"]).any()
    assert "ROI" in win.tabs["b_scan"].ui.valueInfo.text()
    assert "x = 400…799" in win.tabs["b_scan"].ui.valueInfo.text()


def test_presets_keep_the_signal_source_and_the_roi(qtbot, ready, tmp_path):
    win, ctx = ready, ready.context
    ui = win.ui.scanPanel.ui
    _select(ui.comboMode, "b_scan")
    _select(ui.comboSource, "roi")
    ctx.session.set_roi(Roi(100, 200, 299, 263))
    path = ctx.scan.save_preset(tmp_path / "preset.json")
    ctx.session.set_roi(None)
    _select(ui.comboSource, "default")
    ctx.scan.load_preset(path)
    assert ui.comboSource.currentData() == "roi"
    assert ctx.session.roi == Roi(100, 200, 299, 263)
