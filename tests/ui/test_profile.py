"""Profiles: the student profile leaves out tabs and fields and renames texts; the window can
be rebuilt with the other profile while the devices stay connected."""

from __future__ import annotations

import pytest
from shiboken6 import isValid

from oct_ui.core.models import CorrelationMethod, EnvelopeMethod, ScanMode, ScanSource
from oct_ui.infrastructure.config import load_config
from oct_ui.ui.launcher import Launcher
from oct_ui.ui.profile import apply_profile, next_profile
from oct_ui.ui.windows.main_window import MainWindow

FAST_SIM = {"simulation": {"home_duration_s": 0.15, "accel_um_s2": 40_000.0}}


@pytest.fixture
def student(qtbot):
    win = MainWindow(
        load_config(profile="student", overrides=FAST_SIM), simulate=True, persist=False
    )
    qtbot.addWidget(win)
    win.show()
    yield win
    win.close()


def _tab_ids(win) -> list[str]:
    return list(win.tabs)


# ---- what the student profile shows -------------------------------------------------------
def test_the_student_window_has_only_the_three_experiment_tabs(student):
    assert _tab_ids(student) == ["live", "a_scan", "b_scan"]
    bar = student.ui.tabWidget
    assert [bar.tabText(i) for i in range(bar.count())] == ["Justage", "A-Scan", "B-Scan"]


def test_the_expert_window_keeps_everything(window):
    assert _tab_ids(window) == ["live", "a_scan", "b_scan", "analysis", "calibration"]
    scan = window.ui.scanPanel.ui
    for widget in (scan.comboMethod, scan.comboEnvelope, scan.checkSaveRaw, scan.buttonTriggerTest):
        assert not widget.isHidden()
    assert window.ui.actionPresetSave.isVisible()


def test_every_hidden_widget_of_every_profile_exists(student, window):
    for win in (student, window):
        assert apply_profile(win) == [], win.config.profile


def test_a_misspelled_widget_name_is_reported(student):
    student.config.data["profiles"]["student"]["hidden_widgets"]["scan_panel"].append("noSuchBox")
    student.config.data["profiles"]["student"]["hidden_widgets"]["no_root"] = ["x"]
    assert apply_profile(student) == ["scan_panel.noSuchBox", "no_root"]


def test_the_advanced_scan_controls_are_hidden_but_the_experiment_ones_stay(student):
    scan = student.ui.scanPanel.ui
    for widget in (
        scan.comboMethod,
        scan.labelMethod,
        scan.comboEnvelope,
        scan.spinPrerun,
        scan.comboSource,
        scan.checkSaveRaw,
        scan.valuePlanPhase,
        scan.valuePlanContrast,
        scan.buttonTriggerTest,
    ):
        assert widget.isHidden(), widget.objectName()
    for widget in (
        scan.comboMode,
        scan.spinStart,
        scan.spinEnd,
        scan.spinStep,
        scan.spinExposure,
        scan.spinWavelength,
        scan.buttonStart,
        scan.buttonAbort,
        scan.valuePlanDuration,
    ):
        assert not widget.isHidden(), widget.objectName()
    assert scan.labelWavelength.text() == "Wellenlänge der Quelle"


def test_hidden_scan_controls_fall_back_to_the_defaults(student):
    inputs = student.ui.scanPanel.inputs()
    assert inputs.method is CorrelationMethod.TIMESTAMP
    assert inputs.envelope is EnvelopeMethod.LSQ
    assert inputs.source is ScanSource.DEFAULT and not inputs.save_raw
    assert inputs.mode is ScanMode.A_SCAN


def test_the_camera_panel_loses_the_advanced_controls_only(student):
    cam = student.ui.cameraPanel.ui
    for widget in (cam.checkFrameRate, cam.spinFrameRate, cam.valueMissed, cam.buttonRoiApply):
        assert widget.isHidden(), widget.objectName()
    for widget in (cam.spinExposure, cam.spinGain, cam.buttonAutoExposure, cam.valueMaxGray):
        assert not widget.isHidden(), widget.objectName()


def test_the_review_of_a_scan_shows_no_analysis_tools(student):
    a_scan = student.tabs["a_scan"]
    assert a_scan.view.ui.scrollSide.isHidden() and a_scan.view.ui.spectrumPlot.isHidden()
    assert a_scan.ui.buttonOpenAnalysis.isHidden()
    assert not a_scan.ui.buttonExportCsv.isHidden()
    assert a_scan.ui.buttonExportCsv.text() == "Rohdaten exportieren (CSV) …"
    b_scan = student.tabs["b_scan"].ui
    assert b_scan.buttonExportOme.isHidden() and b_scan.buttonOpenAnalysis.isHidden()
    assert not b_scan.buttonExportRaw.isHidden() and not b_scan.buttonExportPng.isHidden()


def test_the_live_tab_hides_the_roi_row_and_keeps_the_fringe_finder(student):
    live = student.tabs["live"].ui
    for widget in (live.checkSelectRoi, live.buttonRoiFull, live.buttonRoiClear, live.valueRoi):
        assert widget.isHidden(), widget.objectName()
    assert not live.groupFringe.isHidden() and live.groupFringe.title() == "Interferenz finden"


def test_a_row_without_its_stretching_item_stays_left_aligned(student, window):
    row = student.tabs["live"].ui.stripLayout  # valueRoi (the stretching item) is hidden
    last = row.itemAt(row.count() - 1)
    assert last.spacerItem() is not None and row.stretch(row.count() - 1) == 1
    expert_row = window.tabs["live"].ui.stripLayout
    assert expert_row.itemAt(expert_row.count() - 1).widget() is window.tabs["live"].ui.valueRoi


def test_the_student_window_fits_the_small_screens(qtbot, student):
    student.resize(1700, 800)
    for index in range(student.ui.tabWidget.count()):
        student.ui.tabWidget.setCurrentIndex(index)
        qtbot.wait(20)
        assert student.minimumSizeHint().width() <= 1700
    student.ui.actionToggleScan.setChecked(False)
    qtbot.wait(50)
    assert student.minimumSizeHint().width() <= 1100


def test_the_preset_actions_are_not_offered_to_students(student):
    assert not student.ui.actionPresetSave.isVisible()
    assert not student.ui.actionPresetLoad.isVisible()
    assert student.ui.actionDataFolder.isVisible()


def test_shortcuts_and_tab_keys_follow_the_visible_tabs(student):
    chords = student.shortcuts.bound_chords()
    assert list(chords.values()).count("switch_tab") == 9  # bound; extra digits do nothing
    student.select_tab(5)  # there is no sixth tab
    assert student.ui.tabWidget.currentIndex() == 0
    student.select_tab(2)
    assert student.tabs["b_scan"] is student.ui.tabWidget.currentWidget()


def test_a_simulated_student_a_scan_runs_and_exports_the_raw_data(qtbot, student, tmp_path):
    ctx = student.context
    with qtbot.waitSignal(ctx.camera.frame_ready, timeout=10_000):
        student.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: ctx.connection.state == "connected", timeout=5000)
    qtbot.waitUntil(lambda: ctx.stage.status is not None, timeout=5000)
    ctx.stage.home()
    qtbot.waitUntil(lambda: ctx.stage.status.is_homed, timeout=10_000)
    ctx.session.set_pixel((640, 512))
    panel = student.ui.scanPanel.ui
    panel.spinStart.setValue(11_996.0)
    panel.spinEnd.setValue(12_004.0)
    panel.spinExposure.setValue(0.5)
    qtbot.waitUntil(lambda: student.ui.scanPanel.ui.buttonStart.isEnabled(), timeout=5000)
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=60_000) as blocker:
        panel.buttonStart.click()
    measurement = blocker.args[0]
    assert not measurement.aborted
    assert student.ui.tabWidget.currentWidget() is student.tabs["a_scan"]
    out = student.tabs["a_scan"].export_csv(tmp_path / "laser.csv")
    rows = [r for r in out.read_text(encoding="utf-8").splitlines() if not r.startswith("#")]
    assert rows[0] == "z_um,raw,envelope" and len(rows) > 50


# ---- switching ---------------------------------------------------------------------------
def test_next_profile_cycles_through_the_names():
    names = ["expert", "student"]
    assert next_profile("expert", names) == "student"
    assert next_profile("student", names) == "expert"
    assert (
        next_profile("other", names) == "other" and next_profile("expert", ["expert"]) == "expert"
    )


def test_the_switch_action_names_the_other_profile(student, window):
    assert student.ui.actionSwitchProfile.toolTip() == (
        "Zum Expertenmodus wechseln (die Geräte werden neu verbunden)"
    )
    assert "Praktikumsmodus" in window.ui.actionSwitchProfile.toolTip()


@pytest.fixture
def launcher(qtbot):
    launcher = Launcher(
        profile="student", window_mode="normal", simulate=True, persist=False, overrides=FAST_SIM
    )
    launcher.start()
    yield launcher
    if launcher.window is not None:
        launcher.window.close()


def test_the_launcher_starts_with_the_profile_and_a_window_title(launcher):
    win = launcher.window
    assert win.config.profile == "student" and _tab_ids(win) == ["live", "a_scan", "b_scan"]
    assert win.windowTitle().startswith("OCT-UI – Praktikum")


def test_the_switch_action_rebuilds_the_window_with_the_other_profile(qtbot, launcher):
    old = launcher.window
    old.ui.actionSwitchProfile.trigger()
    qtbot.waitUntil(lambda: launcher.window is not old, timeout=5000)
    new = launcher.window
    assert new.config.profile == "expert" and len(new.tabs) == 5
    assert (not isValid(old) or not old.isVisible()) and new.isVisible()
    assert new.ui.actionSimulation.isChecked()  # the simulation choice is kept
    new.ui.actionSwitchProfile.trigger()
    qtbot.waitUntil(lambda: launcher.window is not new, timeout=5000)
    assert launcher.window.config.profile == "student"


def test_connected_devices_are_reconnected_after_a_switch(qtbot, launcher):
    old = launcher.window
    with qtbot.waitSignal(old.context.camera.frame_ready, timeout=10_000):
        old.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: old.context.connection.state == "connected", timeout=5000)
    launcher.switch_to("expert")
    new = launcher.window
    assert new is not old and old.context.connection.state == "disconnected"
    qtbot.waitUntil(lambda: new.context.connection.state == "connected", timeout=10_000)
    qtbot.waitUntil(lambda: new.context.camera.is_attached, timeout=5000)


def test_no_switch_while_a_job_runs(qtbot, launcher, monkeypatch):
    win = launcher.window
    monkeypatch.setattr(type(win.context.scan), "is_busy", property(lambda _self: True))
    win._update_profile_action()
    assert not win.ui.actionSwitchProfile.isEnabled()
    assert launcher.switch_to("expert") is win and launcher.window is win
    seen = []
    win.profile_switch_requested.connect(seen.append)
    win.request_profile_switch()  # e.g. called from code: refused with a message
    assert seen == []


def test_switching_to_the_current_profile_does_nothing(launcher):
    win = launcher.window
    assert launcher.switch_to("student") is win
