"""Calibration tab: sync offset and length scale end to end against the simulation."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QTimer
from ui_helpers import home

from oct_ui.core.models import Calibration
from oct_ui.infrastructure.calibration import load_calibration
from oct_ui.infrastructure.config import load_config
from oct_ui.ui.session_state import SessionState

SURFACE_UM = 12_000.0
SCALE_ERROR = 0.003
SIM = {
    "simulation": {
        "home_duration_s": 0.15,
        "accel_um_s2": 1e6,
        "stage_scale_error_rel": SCALE_ERROR,
    },
    "stage": {"max_velocity_um_s": 100_000.0},
    "scan": {"positioning_velocity_um_s": 100_000.0},
}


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


def _tab(window):
    tab = window.tabs["calibration"]
    window.ui.tabWidget.setCurrentWidget(tab)
    return tab


def test_calibration_tab_shows_german_strings_and_the_nominal_state(window):
    ui = _tab(window).ui
    assert window.ui.tabWidget.tabText(window.ui.tabWidget.indexOf(window.tabs["calibration"])) == (
        "Kalibrierung"
    )
    assert ui.groupSync.title().startswith("Sync-Offset")
    assert ui.groupLength.title() == "Längenskala (633-nm-Laser)"
    assert ui.buttonLengthStart.text() == "Messung starten"
    assert ui.valueActiveDate.text() == "nie kalibriert"
    assert ui.valueActiveScale.text().startswith("1.00000")
    assert not ui.buttonSyncStart.isEnabled()  # not connected
    assert not ui.buttonSyncApply.isEnabled() and not ui.buttonLengthApply.isEnabled()
    assert not ui.buttonCalibrationAbort.isEnabled()
    assert not ui.comboWorld.isVisibleTo(window)  # simulation-only control, not connected


def test_length_scale_calibration_end_to_end(qtbot, ready):
    ctx, ui = ready.context, _tab(ready).ui
    assert ui.comboWorld.isVisibleTo(ready)  # simulated devices
    ui.comboWorld.setCurrentIndex(ui.comboWorld.findData("laser_633"))
    ready.ui.scanPanel.ui.spinExposure.setValue(0.1)
    ui.spinLengthStart.setValue(11_950.0)
    ui.spinLengthEnd.setValue(12_050.0)
    ui.spinLengthStep.setValue(60.0)
    states = []
    ctx.scan.state_changed.connect(lambda s: states.append((s, ctx.stage.locked)))
    with qtbot.waitSignal(ctx.calibration.length_finished, timeout=40_000) as blocker:
        ui.buttonLengthStart.click()
        assert not ui.buttonLengthStart.isEnabled() and ui.buttonCalibrationAbort.isEnabled()
    result = blocker.args[0]
    assert states[0] == ("calibrating", True) and states[-1] == ("idle", False)
    assert abs(result.length.scale - (1.0 + SCALE_ERROR)) < 5e-4
    assert "1.00" in ui.valueScale.text() and "nm" in ui.valuePeriod.text()
    assert ui.buttonLengthApply.isEnabled() and not ui.buttonSyncApply.isEnabled()
    assert ui.progressCalibration.value() == 100
    # nothing is applied before the user confirms
    assert ctx.session.calibration.length_scale == 1.0
    ui.buttonLengthApply.click()
    cal = ctx.session.calibration
    assert cal.length_scale == pytest.approx(result.length.scale) and cal.length_date
    assert ui.valueActiveScale.text().startswith(f"{cal.length_scale:.5f}")
    assert ui.valueActiveDate.text() != "nie kalibriert"
    # every following scan applies and records the scale (see the infrastructure tests)
    engine = ctx.scan.engine_config()
    assert engine.length_scale == pytest.approx(cal.length_scale) and engine.sync_offset_ns == 0.0
    assert engine.calibrations["length_scale"] == pytest.approx(cal.length_scale)
    assert engine.calibrations["date"] == cal.date


def test_sync_calibration_end_to_end_and_reset(qtbot, ready):
    ctx, ui = ready.context, _tab(ready).ui
    panel = ready.ui.scanPanel
    surface = SURFACE_UM / (1.0 + SCALE_ERROR)  # the simulated stage is 0.3 % off
    panel.ui.spinStart.setValue(surface - 5.0)
    panel.ui.spinEnd.setValue(surface + 5.0)
    panel.ui.spinPrerun.setValue(4.0)
    panel.ui.spinExposure.setValue(0.5)
    with qtbot.waitSignal(ctx.calibration.sync_finished, timeout=40_000) as blocker:
        ui.buttonSyncStart.click()
    result = blocker.args[0]
    assert -2e6 < result.offset_ns < 0
    assert "µm" in ui.valueSyncFwd.text() and "µs" in ui.valueSyncOffset.text()
    assert ui.syncPlot.n_lines == 2
    ui.buttonSyncApply.click()
    assert ctx.session.calibration.sync_offset_ns == pytest.approx(result.offset_ns)
    assert ui.valueActiveSync.text() == f"{result.offset_ns * 1e-3:.1f} µs"
    assert ctx.scan.engine_config().sync_offset_ns == pytest.approx(result.offset_ns)
    ui.buttonReset.click()
    assert ctx.session.calibration.sync_offset_ns == 0.0
    assert ctx.session.calibration.length_scale == 1.0


def test_calibration_can_be_aborted(qtbot, ready):
    ctx, ui = ready.context, _tab(ready).ui
    ready.ui.scanPanel.ui.spinStart.setValue(11_959.0)
    ready.ui.scanPanel.ui.spinEnd.setValue(11_969.0)
    QTimer.singleShot(400, ui.buttonCalibrationAbort.click)
    with qtbot.waitSignal(ctx.calibration.aborted, timeout=30_000):
        ui.buttonSyncStart.click()
    assert not ctx.scan.is_busy and not ctx.stage.locked
    assert "abgebrochen" in ui.valueCalibrationStatus.text()
    assert not ui.buttonSyncApply.isEnabled() and ctx.calibration.pending_sync is None


def test_calibration_without_a_peak_shows_the_message(qtbot, ready):
    ctx, ui = ready.context, _tab(ready).ui
    panel = ready.ui.scanPanel
    panel.ui.spinStart.setValue(5000.0)
    panel.ui.spinEnd.setValue(5010.0)
    panel.ui.spinPrerun.setValue(4.0)
    with qtbot.waitSignal(ctx.calibration.failed, timeout=40_000):
        ui.buttonSyncStart.click()
    assert "Peak" in ui.valueCalibrationStatus.text()
    assert not ctx.scan.is_busy and not ui.buttonSyncApply.isEnabled()


def test_calibration_start_is_refused_without_a_pixel(qtbot, ready):
    ctx = ready.context
    ctx.session.set_pixel(None)
    messages = []
    ctx.session.message.connect(lambda level, text: messages.append(text))
    assert not ctx.calibration.start_sync()
    assert any("Pixel" in m for m in messages) and not ctx.scan.is_busy


def test_calibration_file_persists_and_overlays_the_config(tmp_path, qtbot):
    config = load_config()
    file = tmp_path / "calibration.json"
    session = SessionState(
        tmp_path, None, calibration=load_calibration(config, file), calibration_file=file
    )
    assert session.calibration == Calibration()
    cal = Calibration(-7.5e5, 1.0031, "2026-10-26T09:00:00", "2026-10-26T10:00:00")
    with qtbot.waitSignal(session.calibration_changed, timeout=100):
        session.set_calibration(cal)
    assert json.loads(file.read_text())["length_scale"] == 1.0031
    again = SessionState(tmp_path, None, calibration=load_calibration(config, file))
    assert again.calibration == cal
