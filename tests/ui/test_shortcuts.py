"""Keyboard shortcuts: they act whichever widget has the focus, the stage stops at once, and
everything except Esc is locked while a scan / search runs."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from ui_helpers import home

from oct_ui.infrastructure.config import load_config
from oct_ui.ui.shortcuts import native_text, shortcut_rows

ALT = Qt.KeyboardModifier.AltModifier
SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier
KEYPAD = Qt.KeyboardModifier.KeypadModifier
KEY = Qt.Key

SIM = {
    "simulation": {"home_duration_s": 0.15, "accel_um_s2": 1e6},
    "stage": {"max_velocity_um_s": 100_000.0},
    "scan": {"positioning_velocity_um_s": 100_000.0},
    "fringe_search": {"fps_cap": 2000.0, "fine_step_um": 0.1, "fine_half_range_um": 10.0},
}


@pytest.fixture
def config():
    return load_config(overrides=SIM)


def _activate(qtbot, win) -> None:
    win.activateWindow()
    qtbot.waitUntil(win.isActiveWindow, timeout=3000)


@pytest.fixture
def ready(qtbot, connected, tmp_path):
    """Connected, homed, pixel picked, window active."""
    ctx = connected.context
    ctx.session.set_data_dir(tmp_path)
    home(qtbot, ctx)
    ctx.session.set_pixel((640, 512))
    ctx.stage.worker.set_velocity(100_000.0)
    _activate(qtbot, connected)
    return connected


def _kin(win):
    return win.context.connection.devices.bench.kinematics


def _settle(qtbot, ctx, z_um: float | None = None) -> None:
    qtbot.waitUntil(
        lambda: (
            ctx.stage.status is not None
            and not ctx.stage.status.is_moving
            and (z_um is None or abs(ctx.stage.status.position_um - z_um) < 0.3)
        ),
        timeout=8000,
    )


def _focus(widget) -> None:
    widget.setFocus()
    assert QApplication.focusWidget() is widget


def _spy(obj, name: str) -> list:
    """Wrap ``obj.name`` and record the call arguments."""
    calls: list = []
    original = getattr(obj, name)

    def wrapper(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    setattr(obj, name, wrapper)
    return calls


# ---- configuration -------------------------------------------------------------------------
def test_config_shortcuts_are_all_valid_and_unique(window):
    chords = window.shortcuts.bound_chords()
    actions = list(chords.values())
    assert actions.count("jog_step") == 6  # +/- and the x10 / /10 variants
    assert actions.count("goto_mark") == 9 and actions.count("switch_tab") == 9
    assert {"stop", "hold_move", "home", "exposure", "start_scan", "help"} <= set(actions)
    assert len(chords) == len(set(chords))  # no key bound twice (duplicates are dropped)
    # stop 1, steps 6, continuous 2, home/target/mark 3, marks 9, exposure 4, auto 1, scan 1,
    # tabs 9, docks 2, open/save/help 3
    assert len(chords) == 41


def test_tooltips_carry_the_native_key_text(window):
    stage, cam = window.ui.stagePanel.ui, window.ui.cameraPanel.ui
    checks = {
        stage.buttonJogMinus: "Alt+Left",
        stage.buttonJogPlus: "Alt+Right",
        stage.buttonJogContPlus: "Alt+Shift+Up",
        stage.buttonJogContMinus: "Alt+Shift+Down",
        stage.buttonHome: "Alt+H",
        stage.buttonStop: "Esc",
        stage.spinTarget: "Alt+G",
        stage.editMarkName: "Alt+M",
        cam.spinExposure: "Alt+Up",
        cam.buttonAutoExposure: "Alt+A",
        window.ui.scanPanel.ui.buttonStart: "Ctrl+Return",
        window.ui.scanPanel.ui.buttonAbort: "Esc",
        window.ui.actionPresetSave: "Ctrl+S",
        window.ui.actionToggleControls: "Ctrl+Shift+[",
        window.ui.actionToggleScan: "Ctrl+Shift+]",
        window.ui.actionShortcutHelp: "F1",
        window.tabs["analysis"].ui.buttonOpen: "Ctrl+O",
    }
    for widget, sequence in checks.items():
        tip = widget.toolTip()
        assert f"({native_text(sequence)}" in tip or f"/ {native_text(sequence)}" in tip, tip
    assert (
        "Einen Schritt in negative Richtung" in stage.buttonJogMinus.toolTip()
    )  # German text kept
    assert native_text("Ctrl+3") in window.ui.tabWidget.tabToolTip(2)
    assert native_text("Alt+1") in stage.listMarks.toolTip()


# ---- stage keys ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name", ["spinJogStep", "spinTarget", "spinVelocity", "listMarks", "editMarkName"]
)
def test_jog_step_keys_work_while_any_widget_has_the_focus(qtbot, ready, name):
    """Spin boxes, line edits and lists claim Alt+Arrows (ShortcutOverride): the application
    filter must get there first."""
    ctx = ready.context
    widget = getattr(ready.ui.stagePanel.ui, name)
    _focus(widget)
    p0 = ctx.stage.status.position_um
    QTest.keyClick(widget, KEY.Key_Right, ALT)
    _settle(qtbot, ctx, p0 + 50.0)
    QTest.keyClick(widget, KEY.Key_Left, ALT)
    _settle(qtbot, ctx, p0)
    QTest.keyClick(widget, KEY.Key_Right, ALT | SHIFT)  # step x 10
    _settle(qtbot, ctx, p0 + 500.0)
    QTest.keyClick(widget, KEY.Key_Left, ALT | CTRL)  # step / 10
    _settle(qtbot, ctx, p0 + 495.0)
    assert QApplication.focusWidget() is widget  # the key did not move the focus


def test_macos_arrow_keys_carry_the_keypad_flag(qtbot, ready):
    ctx = ready.context
    spin = ready.ui.stagePanel.ui.spinJogStep
    _focus(spin)
    p0 = ctx.stage.status.position_um
    QTest.keyClick(spin, KEY.Key_Right, ALT | KEYPAD)
    _settle(qtbot, ctx, p0 + 50.0)


def test_key_auto_repeat_does_not_queue_moves(qtbot, ready):
    ctx = ready.context
    spin = ready.ui.stagePanel.ui.spinJogStep
    _focus(spin)
    calls = _spy(ctx.stage.worker, "move_to")
    p0 = ctx.stage.status.position_um
    QTest.keyPress(spin, KEY.Key_Right, ALT)
    for _ in range(40):  # the operating system repeats the held key
        event = QKeyEvent(QEvent.Type.KeyPress, KEY.Key_Right, ALT, "", True, 1)
        QApplication.sendEvent(spin, event)
    QTest.keyRelease(spin, KEY.Key_Right, ALT)
    _settle(qtbot, ctx, p0 + 50.0)
    assert len(calls) == 1


def test_quick_presses_add_up_instead_of_repeating_the_stale_position(qtbot, ready):
    ctx = ready.context
    spin = ready.ui.stagePanel.ui.spinJogStep
    _focus(spin)
    p0 = ctx.stage.status.position_um
    for _ in range(3):  # faster than the status poll
        QTest.keyClick(spin, KEY.Key_Right, ALT)
    _settle(qtbot, ctx, p0 + 150.0)


def test_continuous_move_runs_while_the_keys_are_held_and_stops_on_release(qtbot, ready):
    ctx, kin = ready.context, _kin(ready)
    ctx.stage.worker.set_velocity(2000.0)
    spin = ready.ui.stagePanel.ui.spinTarget
    _focus(spin)
    p0 = ctx.stage.status.position_um
    QTest.keyPress(spin, KEY.Key_Up, ALT | SHIFT)
    assert ready.shortcuts.holding
    assert ready.ui.stagePanel.ui.buttonJogContPlus.isDown()
    qtbot.waitUntil(kin.is_moving, timeout=3000)
    qtbot.wait(250)  # ~ 500 um at 2000 um/s
    for _ in range(10):  # auto-repeat, even with the Alt modifier already released
        QApplication.sendEvent(spin, QKeyEvent(QEvent.Type.KeyPress, KEY.Key_Up, SHIFT, "", True))
    t0 = time.perf_counter()
    QTest.keyRelease(spin, KEY.Key_Up, ALT | SHIFT)
    assert not kin.is_moving()
    assert time.perf_counter() - t0 < 0.1
    assert not ready.shortcuts.holding and not ready.ui.stagePanel.ui.buttonJogContPlus.isDown()
    qtbot.wait(150)
    p1 = kin.encoder_position_um()
    assert p1 > p0 + 50.0  # it really travelled in the + direction
    qtbot.wait(150)
    assert kin.encoder_position_um() == p1  # and stays where it stopped


def test_continuous_move_minus_and_release_of_a_modifier_key_stops_it(qtbot, ready):
    ctx, kin = ready.context, _kin(ready)
    ctx.stage.worker.set_velocity(2000.0)
    ctx.stage.move_to(2000.0)
    _settle(qtbot, ctx, 2000.0)
    spin = ready.ui.stagePanel.ui.spinTarget
    _focus(spin)
    QTest.keyPress(spin, KEY.Key_Down, ALT | SHIFT)
    qtbot.waitUntil(kin.is_moving, timeout=3000)
    QTest.keyRelease(spin, KEY.Key_Alt)  # the key is still down, but the combination is broken
    assert not kin.is_moving() and not ready.shortcuts.holding
    assert kin.encoder_position_um() < 2000.0


def test_a_tap_shorter_than_the_queue_never_moves_the_stage(qtbot, ready):
    """Press and release before the worker thread executed the jog: the stop wins."""
    ctx, kin = ready.context, _kin(ready)
    ctx.stage.worker.set_velocity(1000.0)
    spin = ready.ui.stagePanel.ui.spinTarget
    _focus(spin)
    p0 = kin.encoder_position_um()
    for _ in range(5):
        QTest.keyPress(spin, KEY.Key_Up, ALT | SHIFT)
        QTest.keyRelease(spin, KEY.Key_Up, ALT | SHIFT)
    qtbot.wait(400)
    assert not kin.is_moving()
    assert abs(kin.encoder_position_um() - p0) < 30.0  # at most a few ms of travel


def test_losing_the_application_focus_ends_a_continuous_move(qtbot, ready):
    kin = _kin(ready)
    ready.context.stage.worker.set_velocity(2000.0)
    spin = ready.ui.stagePanel.ui.spinTarget
    _focus(spin)
    QTest.keyPress(spin, KEY.Key_Up, ALT | SHIFT)
    qtbot.waitUntil(kin.is_moving, timeout=3000)
    ready.shortcuts._on_app_state(Qt.ApplicationState.ApplicationInactive)
    assert not kin.is_moving() and not ready.shortcuts.holding


def test_home_target_marks_keys(qtbot, ready):
    ctx, ui = ready.context, ready.ui.stagePanel.ui
    ctx.session.add_mark("A", 2000.0)
    ctx.session.add_mark("B", 3000.0)
    _focus(ui.spinVelocity)
    QTest.keyClick(ui.spinVelocity, KEY.Key_2, ALT)  # go to mark 2
    _settle(qtbot, ctx, 3000.0)
    assert ui.listMarks.currentRow() == 1
    QTest.keyClick(ui.spinVelocity, KEY.Key_1, ALT)
    _settle(qtbot, ctx, 2000.0)
    QTest.keyClick(ui.spinVelocity, KEY.Key_9, ALT)  # no mark 9: nothing happens
    qtbot.wait(100)
    assert abs(ctx.stage.status.position_um - 2000.0) < 0.3
    # Alt+G: the target field with its text selected; Enter moves there
    QTest.keyClick(ui.spinVelocity, KEY.Key_G, ALT)
    assert QApplication.focusWidget() is ui.spinTarget
    assert ui.spinTarget.lineEdit().selectedText() != ""
    QTest.keyClicks(ui.spinTarget, "2500")
    QTest.keyClick(ui.spinTarget, KEY.Key_Return)
    _settle(qtbot, ctx, 2500.0)
    # Alt+M: the mark name field; Enter stores the mark at the current position
    QTest.keyClick(ui.spinTarget, KEY.Key_M, ALT)
    assert QApplication.focusWidget() is ui.editMarkName
    QTest.keyClicks(ui.editMarkName, "Fokus")
    QTest.keyClick(ui.editMarkName, KEY.Key_Return)
    assert any(m.name == "Fokus" and abs(m.position_um - 2500.0) < 0.3 for m in ctx.session.marks)
    # Alt+H: homing
    homes = _spy(ctx.stage, "home")
    QTest.keyClick(ui.editMarkName, KEY.Key_H, ALT)
    assert len(homes) == 1
    qtbot.waitUntil(lambda: ctx.stage.moves_allowed, timeout=5000)


def test_stage_keys_are_ignored_until_the_stage_is_homed(qtbot, connected):
    win, ctx = connected, connected.context
    _activate(qtbot, win)
    spin = win.ui.stagePanel.ui.spinJogStep
    _focus(spin)
    steps, holds = _spy(ctx.stage, "jog_step"), _spy(ctx.stage, "jog_start")
    QTest.keyClick(spin, KEY.Key_Right, ALT)
    QTest.keyPress(spin, KEY.Key_Up, ALT | SHIFT)
    QTest.keyRelease(spin, KEY.Key_Up, ALT | SHIFT)
    assert steps == [] and holds == [] and not win.shortcuts.holding
    homes = _spy(ctx.stage, "home")
    QTest.keyClick(spin, KEY.Key_H, ALT)  # homing is allowed
    assert len(homes) == 1
    qtbot.waitUntil(lambda: ctx.stage.moves_allowed, timeout=5000)


def test_escape_stops_the_stage_from_any_focus(qtbot, ready):
    ctx, kin = ready.context, _kin(ready)
    ctx.stage.worker.set_velocity(1000.0)
    ctx.stage.move_to(20_000.0)
    qtbot.waitUntil(kin.is_moving, timeout=3000)
    spin = ready.ui.cameraPanel.ui.spinExposure
    _focus(spin)
    QTest.keyClick(spin, KEY.Key_Escape)
    assert not kin.is_moving()
    assert ctx.session.pixel == (640, 512)  # Esc stops, it does not clear the picked pixel


# ---- camera keys ---------------------------------------------------------------------------
def test_exposure_keys_scale_the_exposure_while_the_spin_box_has_the_focus(qtbot, ready):
    ctx, ui = ready.context, ready.ui.cameraPanel.ui
    spin = ui.spinExposure
    _focus(spin)
    expected = spin.value()
    for key, mods, factor in (
        (KEY.Key_Up, ALT, 1.1),  # not the spin box' own +0.5 step
        (KEY.Key_Down, ALT, 1 / 1.1),
        (KEY.Key_Plus, ALT | SHIFT, 2.0),  # what the keyboard reports for Shift+=
        (KEY.Key_Equal, ALT | SHIFT, 2.0),
        (KEY.Key_Underscore, ALT | SHIFT, 0.5),  # Shift+-
        (KEY.Key_Minus, ALT | SHIFT, 0.5),
    ):
        QTest.keyClick(spin, key, mods)
        expected = round(expected * factor, 2)
        assert spin.value() == pytest.approx(expected, abs=1e-9), key
    qtbot.waitUntil(  # the debounced final value reaches the camera
        lambda: abs(ctx.camera.settings.exposure_ms - expected) < 0.02, timeout=5000
    )


def test_exposure_keys_never_get_stuck_at_the_precision_limit(qtbot, ready):
    spin = ready.ui.cameraPanel.ui.spinExposure
    spin.blockSignals(True)
    spin.setValue(0.02)
    spin.blockSignals(False)
    _focus(spin)
    QTest.keyClick(spin, KEY.Key_Up, ALT)
    assert spin.value() > 0.02  # 0.02 x 1.1 rounds to 0.02: one digit up instead


def test_auto_exposure_key(qtbot, ready):
    ctx = ready.context
    spin = ready.ui.stagePanel.ui.spinJogStep
    _focus(spin)
    calls = _spy(ctx.camera, "start_auto_exposure")
    QTest.keyClick(spin, KEY.Key_A, ALT)
    assert len(calls) == 1


# ---- scan: start, lock, abort ----------------------------------------------------------------
def _scan_range(win, start=11_900.0, end=12_100.0) -> None:
    ui = win.ui.scanPanel.ui
    ui.spinStart.setValue(start)
    ui.spinEnd.setValue(end)
    ui.spinPrerun.setValue(4.0)
    ui.spinExposure.setValue(0.5)


def test_ctrl_return_starts_the_scan_locks_the_keys_and_escape_aborts_it(qtbot, ready):
    win, ctx = ready, ready.context
    _scan_range(win)
    spin = win.ui.stagePanel.ui.spinTarget
    _focus(spin)
    QTest.keyClick(spin, KEY.Key_Return, CTRL)
    qtbot.waitUntil(lambda: ctx.scan.state == "scanning", timeout=3000)
    # everything but Esc is locked while the scan owns the devices
    steps, holds = _spy(ctx.stage, "jog_step"), _spy(ctx.stage, "jog_start")
    expo = _spy(ctx.camera, "scale_exposure")
    starts = _spy(ctx.scan, "start_scan")
    target = win.ui.tabWidget
    QTest.keyClick(target, KEY.Key_Right, ALT)
    QTest.keyClick(target, KEY.Key_Up, ALT)
    QTest.keyPress(target, KEY.Key_Up, ALT | SHIFT)
    QTest.keyRelease(target, KEY.Key_Up, ALT | SHIFT)
    QTest.keyClick(target, KEY.Key_Return, CTRL)
    assert steps == [] and holds == [] and expo == [] and starts == []
    with qtbot.waitSignal(ctx.scan.scan_finished, timeout=20_000) as blocker:
        QTest.keyClick(target, KEY.Key_Escape)
    assert blocker.args[0].aborted
    assert ctx.scan.state == "idle"


def test_escape_aborts_the_fringe_search(qtbot, ready):
    win, ctx = ready, ready.context
    ctx.stage.move_to(11_000.0)
    _settle(qtbot, ctx, 11_000.0)
    assert ctx.live.start_search(10_000.0)
    qtbot.waitUntil(lambda: ctx.scan.state == "searching", timeout=3000)
    qtbot.wait(300)
    with qtbot.waitSignal(ctx.live.search_finished, timeout=20_000) as blocker:
        QTest.keyClick(win.ui.tabWidget, KEY.Key_Escape)
    assert blocker.args[0].aborted
    assert not ctx.scan.is_busy


# ---- window keys ---------------------------------------------------------------------------
def test_tab_dock_and_dialog_keys(qtbot, ready):
    win = ready
    spin = win.ui.cameraPanel.ui.spinExposure
    _focus(spin)
    for n in range(1, win.ui.tabWidget.count() + 1):
        QTest.keyClick(spin, getattr(KEY, f"Key_{n}"), CTRL)
        assert win.ui.tabWidget.currentIndex() == n - 1
    QTest.keyClick(spin, KEY.Key_9, CTRL)  # no ninth tab: stays
    assert win.ui.tabWidget.currentIndex() == win.ui.tabWidget.count() - 1
    # docks, with the key as the platform reports it (BraceLeft with Shift on a US keyboard)
    assert win.ui.dockControls.isVisible() and win.ui.dockScan.isVisible()
    QTest.keyClick(spin, KEY.Key_BraceLeft, CTRL | SHIFT)
    assert not win.ui.dockControls.isVisible()
    QTest.keyClick(win.ui.tabWidget, KEY.Key_BracketLeft, CTRL | SHIFT)
    assert win.ui.dockControls.isVisible()
    QTest.keyClick(win.ui.tabWidget, KEY.Key_BracketRight, CTRL | SHIFT)
    assert not win.ui.dockScan.isVisible()
    QTest.keyClick(win.ui.tabWidget, KEY.Key_BraceRight, CTRL | SHIFT)
    assert win.ui.dockScan.isVisible()


def test_f1_shows_the_shortcut_table_built_from_the_config(qtbot, ready, config):
    win = ready
    QTest.keyClick(win.ui.tabWidget, KEY.Key_F1)
    dialog = win._shortcut_dialog
    assert dialog is not None and dialog.isVisible()
    assert dialog.windowTitle() == "Tastenkürzel"
    table = dialog.ui.tableShortcuts
    rows = shortcut_rows(config, win.ui.tabWidget.count())
    texts = [table.item(r, 1).text() for r in range(table.rowCount()) if table.item(r, 1)]
    assert texts == [r.native() for r in rows]
    assert native_text("Alt+Left") in texts[1]
    QTest.keyClick(win.ui.tabWidget, KEY.Key_F1)  # toggles
    assert not dialog.isVisible()
    win.ui.actionShortcutHelp.trigger()
    assert dialog.isVisible()
    dialog.ui.buttonClose.click()
    assert not dialog.isVisible()


def test_open_and_save_keys_use_the_file_dialogs(qtbot, ready, monkeypatch):
    win = ready
    opened, saved = [], []

    def fake_open(*args, **kwargs):
        opened.append(args)
        return "", ""

    def fake_save(*args, **kwargs):
        saved.append(args)
        return "", ""

    monkeypatch.setattr("oct_ui.ui.tabs.analysis_tab.QFileDialog.getOpenFileName", fake_open)
    monkeypatch.setattr("oct_ui.ui.windows.main_window.QFileDialog.getSaveFileName", fake_save)
    spin = win.ui.stagePanel.ui.spinTarget
    _focus(spin)
    QTest.keyClick(spin, KEY.Key_O, CTRL)
    assert len(opened) == 1 and win.ui.tabWidget.currentWidget() is win.tabs["analysis"]
    QTest.keyClick(spin, KEY.Key_S, CTRL)
    assert len(saved) == 1


def test_shortcuts_are_off_after_the_window_closed(qtbot, config):
    from oct_ui.ui.windows.main_window import MainWindow

    win = MainWindow(config, simulate=True, persist=False)
    qtbot.addWidget(win)
    win.show()
    win.close()
    assert not win.shortcuts._installed


def test_option_digit_falls_back_to_the_macos_virtual_key(monkeypatch):
    """Option+1 can arrive as a composed character: the virtual key identifies the digit."""
    from oct_ui.ui import shortcuts

    monkeypatch.setattr(shortcuts.sys, "platform", "darwin")
    event = QKeyEvent(QEvent.Type.KeyPress, 0xA1, ALT, 0, 0x12, 0, "¡")
    assert shortcuts.chord_from_event(event) == shortcuts.chord_for_key(KEY.Key_1, ALT.value)
    plain = QKeyEvent(QEvent.Type.KeyPress, KEY.Key_Right, ALT | KEYPAD)
    assert shortcuts.chord_from_event(plain) == shortcuts.chord_for_key(KEY.Key_Right, ALT.value)
