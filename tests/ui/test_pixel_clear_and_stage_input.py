"""Clearing the picked pixel (button, context menu), dragging the crosshair, and the stage
panel's input handling (Enter in the target field, continuous-move buttons)."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from ui_helpers import home

from oct_ui.infrastructure.config import load_config

FAST = {"simulation": {"home_duration_s": 0.15, "accel_um_s2": 1e6}}


@pytest.fixture
def config():
    return load_config(overrides=FAST)


@pytest.fixture
def homed(qtbot, connected):
    home(qtbot, connected.context)
    return connected


def _arrived(ctx, z_um: float):
    return lambda: (
        not ctx.stage.status.is_moving and abs(ctx.stage.status.position_um - z_um) < 0.05
    )


# ---- pixel ---------------------------------------------------------------------------------
def test_clear_pixel_button_removes_marker_stops_tracking_and_blocks_the_a_scan(qtbot, homed):
    win, ctx = homed, homed.context
    live = win.tabs["live"]
    ui = live.ui
    missing = ctx.scan._cfg.message("err_missing_pixel")
    assert ui.buttonClearPixel.text() == "Pixel löschen" and not ui.buttonClearPixel.isEnabled()
    assert ctx.scan.start_blocker == missing  # none picked yet
    ui.cameraView.pixel_clicked.emit(300, 400)
    assert ctx.session.pixel == (300, 400) and ui.buttonClearPixel.isEnabled()
    assert ui.cameraView._marker.isVisible() and ctx.live.tracking
    qtbot.waitUntil(lambda: ctx.live.tracker.last_value is not None, timeout=4000)
    assert ctx.scan.start_blocker != missing

    with qtbot.waitSignal(ctx.session.pixel_changed, timeout=1000):
        ui.buttonClearPixel.click()
    assert ctx.session.pixel is None
    assert not ui.cameraView._marker.isVisible() and not ui.buttonClearPixel.isEnabled()
    assert not ctx.live.tracking  # the fringe tracker stopped ...
    assert ctx.live.tracker.last_value is None  # ... and forgot its data
    assert ui.valuePicked.text() == live._pixel_text  # "Kein Pixel gewählt"
    # the scan panel is back to the "missing pixel" error as before
    assert ctx.scan.start_blocker == missing
    assert not win.ui.scanPanel.ui.buttonStart.isEnabled()
    assert "Pixel" in win.ui.scanPanel.ui.valueSource.text()
    # the frames no longer reach the tracker
    before = ctx.live.tracker.version
    qtbot.wait(300)
    assert ctx.live.tracker.version == before
    # picking again works
    ui.cameraView.pixel_clicked.emit(50, 60)
    assert ctx.session.pixel == (50, 60) and ctx.live.tracking


def test_right_click_menu_clears_the_pixel(qtbot, homed):
    ctx = homed.context
    view = homed.tabs["live"].ui.cameraView
    (action,) = view.build_context_menu().actions()
    assert action.text() == "Pixel löschen" and not action.isEnabled()  # nothing to clear
    ctx.session.set_pixel((10, 20))
    (action,) = view.build_context_menu().actions()
    assert action.isEnabled()
    action.trigger()
    assert ctx.session.pixel is None


def test_right_click_in_the_image_opens_the_menu(qtbot, homed):
    view = homed.tabs["live"].ui.cameraView
    homed.ui.tabWidget.setCurrentWidget(homed.tabs["live"])
    homed.context.session.set_pixel((300, 400))
    qtbot.wait(100)
    center = view.mapFromScene(view._vb.sceneBoundingRect().center())
    QTest.mouseClick(
        view.viewport(), Qt.MouseButton.RightButton, pos=QPoint(center.x(), center.y())
    )
    qtbot.waitUntil(lambda: view._menu is not None and view._menu.isVisible(), timeout=2000)
    assert view._menu.actions()[0].isEnabled()
    view._menu.close()


def test_escape_does_not_clear_the_pixel(qtbot, homed):
    ctx = homed.context
    ctx.session.set_pixel((10, 20))
    QTest.keyClick(homed.ui.tabWidget, Qt.Key.Key_Escape)
    assert ctx.session.pixel == (10, 20)


def test_dragging_the_crosshair_picks_the_pixel_under_it(qtbot, homed):
    ctx = homed.context
    view = homed.tabs["live"].ui.cameraView
    ctx.session.set_pixel((100, 100))
    view._marker.setPos(250.7, 301.2)  # dropped between two pixels
    view._on_marker_dragged()  # what sigPositionChangeFinished calls
    assert ctx.session.pixel == (250, 301)
    pos = view._marker.pos()
    assert (pos.x(), pos.y()) == (250.5, 301.5)  # snapped to the pixel centre
    view._marker.setPos(5000.0, -20.0)  # dragged out of the image: clamped to the shown ROI
    view._on_marker_dragged()
    assert ctx.session.pixel == (1279, 0)


# ---- stage panel ---------------------------------------------------------------------------
def test_enter_in_the_target_field_moves_like_the_go_button(qtbot, homed):
    ctx, ui = homed.context, homed.ui.stagePanel.ui
    panel = homed.ui.stagePanel
    ui.spinTarget.setFocus()
    ui.spinTarget.selectAll()
    QTest.keyClicks(ui.spinTarget, "4321")
    with qtbot.waitSignal(panel.goto_requested, timeout=1000) as blocker:
        QTest.keyClick(ui.spinTarget, Qt.Key.Key_Return)
    assert blocker.args == [pytest.approx(4321.0)]
    qtbot.waitUntil(_arrived(ctx, 4321.0), timeout=6000)
    # the keypad Enter does the same, and so does the button
    ui.spinTarget.selectAll()
    QTest.keyClicks(ui.spinTarget, "100")
    QTest.keyClick(ui.spinTarget, Qt.Key.Key_Enter)
    qtbot.waitUntil(_arrived(ctx, 100.0), timeout=6000)
    ui.spinTarget.setValue(200.0)
    ui.buttonGoTo.click()
    qtbot.waitUntil(_arrived(ctx, 200.0), timeout=6000)


def test_target_field_is_not_overwritten_by_status_updates_while_typing(qtbot, homed):
    ui = homed.ui.stagePanel.ui
    ui.spinTarget.setFocus()
    ui.spinTarget.selectAll()
    QTest.keyClicks(ui.spinTarget, "777")
    qtbot.wait(300)  # several status polls
    assert ui.spinTarget.lineEdit().text().startswith("777")


@pytest.mark.parametrize("button, sign", [("buttonJogContPlus", 1), ("buttonJogContMinus", -1)])
def test_continuous_move_button_release_stops_the_stage_at_once(qtbot, homed, button, sign):
    """Button released -> StageController -> StageWorker -> adapter ``stop`` in < 100 ms."""
    ctx = homed.context
    kin = ctx.connection.devices.bench.kinematics
    ctx.stage.move_to(2000.0)
    qtbot.waitUntil(_arrived(ctx, 2000.0), timeout=5000)
    ctx.stage.worker.set_velocity(2000.0)
    btn = getattr(homed.ui.stagePanel.ui, button)
    stops = []
    ctx.stage.stop_requested.connect(lambda: stops.append(1))
    QTest.mousePress(btn, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(kin.is_moving, timeout=3000)
    qtbot.wait(200)
    t0 = time.perf_counter()
    QTest.mouseRelease(btn, Qt.MouseButton.LeftButton)
    latency = time.perf_counter() - t0
    assert not kin.is_moving()
    assert latency < 0.1
    assert (kin.encoder_position_um() - 2000.0) * sign > 20.0  # moved in the right direction
    assert stops == []  # releasing a jog button must not abort anything else
    p = kin.encoder_position_um()
    qtbot.wait(150)
    assert kin.encoder_position_um() == p
