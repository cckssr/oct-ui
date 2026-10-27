from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QObject, Qt
from ui_helpers import home

from oct_ui.core.models import CameraSettings, Roi, StripOrientation
from oct_ui.infrastructure.devices.discovery import DeviceSet
from oct_ui.infrastructure.mocks import SimulationBench
from oct_ui.ui.tabs import TabBase, TabRegistry
from oct_ui.ui.windows.main_window import MainWindow


def test_window_constructs_in_simulation_with_german_strings(window):
    ui = window.ui
    assert ui.actionConnect.text() == "Verbinden"
    assert ui.actionSimulation.isChecked()
    assert ui.devicesPanel.title() == "Geräte"
    assert ui.cameraPanel.ui.buttonRoiReset.text() == "Zurücksetzen"
    assert ui.stagePanel.ui.valueHomeState.text() == "Getrennt"
    assert [ui.tabWidget.tabText(i) for i in range(ui.tabWidget.count())] == [
        "Live",
        "A-Scan",
        "B-Scan",
        "Auswertung",
        "Kalibrierung",
    ]
    assert list(window.tabs) == ["live", "a_scan", "b_scan", "analysis", "calibration"]


def test_every_string_key_resolves_to_a_widget(window, config):
    """A typo in config.json must not silently leave a widget untranslated."""
    forms = {
        "devices_panel": window.ui.devicesPanel,
        "camera_panel": window.ui.cameraPanel,
        "stage_panel": window.ui.stagePanel,
        "live_tab": window.tabs["live"],
        "scan_panel": window.ui.scanPanel,
        "a_scan_tab": window.tabs["a_scan"],
        "a_scan_actions": window.tabs["a_scan"],
        "b_scan_tab": window.tabs["b_scan"],
        "analysis_tab": window.tabs["analysis"],
        "main_window": window,
    }
    for form, root in forms.items():
        for key in config.section("ui")[form]:
            name = key.partition("@")[0]
            if "_" in name or name == "self":
                continue
            assert root.findChild(QObject, name) is not None, f"{form}.{key}"


def test_no_text_left_empty_or_raw_key(window):
    from PySide6.QtWidgets import QAbstractButton, QGroupBox, QLabel

    for w in window.findChildren(QAbstractButton):
        if w.objectName().startswith(("button", "check", "radio")):
            assert w.text() and "." not in w.text(), w.objectName()
    for w in window.findChildren(QGroupBox):
        assert w.title()
    for w in window.findChildren(QLabel):
        if w.objectName().startswith("label"):
            assert w.text(), w.objectName()


def test_start_state_nothing_connected(window):
    assert window.context.connection.state == "disconnected"
    assert not window.ui.actionDisconnect.isEnabled()
    assert not window.ui.cameraPanel.ui.spinExposure.isEnabled()
    assert not window.ui.stagePanel.ui.buttonHome.isEnabled()


def test_connect_simulation(qtbot, connected):
    ctx = connected.context
    ui = connected.ui
    assert ctx.camera.is_attached and ctx.stage.is_attached
    assert ui.devicesPanel.ui.ledCamera.state == "ok"
    assert ui.devicesPanel.ui.ledStage.state == "ok"
    assert not ui.actionConnect.isEnabled() and ui.actionDisconnect.isEnabled()
    assert not ui.actionSimulation.isEnabled()
    assert ui.cameraPanel.ui.spinExposure.value() == pytest.approx(3.0)
    # the image arrived in the view
    qtbot.waitUntil(lambda: ui.tabWidget.currentWidget().ui.cameraView.image_item.image is not None)
    qtbot.waitUntil(lambda: "fps" in ui.cameraPanel.ui.valueFps.text(), timeout=4000)
    assert "x = 0, y = 0, 1280" in ui.cameraPanel.ui.valueRoi.text()


def test_disconnect_and_reconnect(qtbot, connected):
    ctx = connected.context
    connected.ui.actionDisconnect.trigger()
    assert ctx.connection.state == "disconnected"
    assert not ctx.camera.is_attached and not ctx.stage.is_attached
    assert connected.ui.devicesPanel.ui.ledCamera.state == "off"
    with qtbot.waitSignal(ctx.camera.frame_ready, timeout=10_000):
        connected.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: ctx.connection.state == "connected", timeout=5000)


def test_connection_failure_sets_error_led(qtbot, window):
    bench = SimulationBench()
    cam, st = bench.make_camera(), bench.make_stage()

    def fail() -> None:
        raise OSError("device busy")

    cam.open = fail
    window.context.connection._factory = lambda _cfg, _sim: DeviceSet(cam, st, True, bench)
    messages: list[tuple[str, str]] = []
    window.context.connection.message.connect(lambda lvl, txt: messages.append((lvl, txt)))
    window.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: window.context.connection.state == "connected", timeout=5000)
    assert window.ui.devicesPanel.ui.ledCamera.state == "error"
    assert window.ui.devicesPanel.ui.ledStage.state == "ok"
    assert any(lvl == "error" and "device busy" in txt for lvl, txt in messages)
    assert not window.context.camera.is_attached and window.context.stage.is_attached


def test_pixel_pick_updates_state_and_marker(qtbot, connected):
    ctx = connected.context
    live = connected.tabs["live"]
    view = live.ui.cameraView
    with qtbot.waitSignal(ctx.session.pixel_changed, timeout=1000):
        view.pixel_clicked.emit(300, 400)
    assert ctx.session.pixel == (300, 400)
    assert view._marker.isVisible()
    pos = view._marker.pos()
    assert (pos.x(), pos.y()) == (300.5, 400.5)
    qtbot.waitUntil(lambda: "(300, 400)" in live.ui.valuePicked.text(), timeout=4000)


def test_click_in_scene_picks_pixel(qtbot, connected):
    """A real left click on the image maps scene coordinates to sensor pixels."""
    from PySide6.QtCore import QPointF, Qt

    ctx = connected.context
    view = connected.tabs["live"].ui.cameraView
    view.resize(900, 600)
    qtbot.waitUntil(lambda: view.image_item.image is not None)
    target = view._vb.mapViewToScene(QPointF(640.5, 512.5))

    class Click:
        def button(self):
            return Qt.MouseButton.LeftButton

        def double(self):
            return False

        def scenePos(self):
            return target

    view._on_mouse_clicked(Click())
    assert ctx.session.pixel == (640, 512)


def test_strip_orientation_and_width_update_session(qtbot, connected):
    ctx = connected.context
    live = connected.tabs["live"]
    qtbot.waitUntil(lambda: ctx.session.strip_center is not None, timeout=3000)
    assert ctx.session.strip_center == 512
    live.ui.radioStripVertical.setChecked(True)
    assert ctx.session.strip_orientation == StripOrientation.VERTICAL
    assert ctx.session.strip_center == 640
    live.ui.spinStripWidth.setValue(16)
    assert ctx.session.strip_width == 16
    live.ui.cameraView.strip_center_changed.emit(321)
    assert ctx.session.strip_center == 321


def test_moves_blocked_until_homed(qtbot, connected):
    ctx = connected.context
    messages: list[tuple[str, str]] = []
    ctx.stage.message.connect(lambda lvl, txt: messages.append((lvl, txt)))
    assert connected.ui.stagePanel.ui.valueHomeState.text() == "Referenzfahrt erforderlich"
    assert not connected.ui.stagePanel.ui.buttonGoTo.isEnabled()
    ctx.stage.move_to(500.0)
    assert messages[-1][0] == "warning" and "Referenzfahrt" in messages[-1][1]
    assert not ctx.stage.status.is_moving


def test_home_and_move_updates_position_readout(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.stagePanel
    home(qtbot, ctx)
    assert panel.ui.valueHomeState.text() == "Referenziert"
    assert panel.ui.buttonGoTo.isEnabled()
    ctx.stage.set_velocity(2600.0)
    panel.ui.spinTarget.setValue(500.0)
    panel.ui.buttonGoTo.click()
    qtbot.waitUntil(lambda: ctx.stage.status.is_moving, timeout=3000)
    qtbot.waitUntil(lambda: panel.ui.valuePosition.text() == "500.00 µm", timeout=6000)
    assert connected._label_stage.text().startswith("Stage:")


def test_jog_step_buttons(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.stagePanel
    home(qtbot, ctx)
    ctx.stage.worker.set_velocity(2600.0)
    panel.ui.spinJogStep.setValue(100.0)
    panel.ui.buttonJogPlus.click()
    qtbot.waitUntil(
        lambda: (
            ctx.stage.status.position_um == pytest.approx(100.0, abs=0.03)
            and not ctx.stage.status.is_moving
        ),
        timeout=5000,
    )
    panel.ui.buttonJogMinus.click()
    qtbot.waitUntil(
        lambda: (
            ctx.stage.status.position_um == pytest.approx(0.0, abs=0.03)
            and not ctx.stage.status.is_moving
        ),
        timeout=5000,
    )


def test_continuous_jog_runs_until_released(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.stagePanel
    home(qtbot, ctx)
    ctx.stage.worker.set_velocity(2600.0)
    panel.ui.buttonJogContPlus.pressed.emit()
    qtbot.waitUntil(lambda: ctx.stage.status.position_um > 50.0, timeout=3000)
    panel.ui.buttonJogContPlus.released.emit()
    qtbot.waitUntil(lambda: not ctx.stage.status.is_moving, timeout=3000)
    assert ctx.stage.status.position_um < 25_000.0


def test_marks_add_goto_delete(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.stagePanel
    home(qtbot, ctx)
    ctx.stage.worker.set_velocity(2600.0)
    ctx.stage.move_to(200.0)
    qtbot.waitUntil(
        lambda: ctx.stage.status.position_um == pytest.approx(200.0, abs=0.03), timeout=5000
    )
    panel.ui.editMarkName.setText("Glas oben")
    panel.ui.buttonMarkAdd.click()
    assert [m.name for m in ctx.session.marks] == ["Glas oben"]
    assert "Glas oben" in panel.ui.listMarks.item(0).text()
    ctx.stage.move_to(0.0)
    qtbot.waitUntil(
        lambda: ctx.stage.status.position_um < 0.03 and not ctx.stage.status.is_moving, timeout=5000
    )
    panel.ui.listMarks.setCurrentRow(0)
    panel.ui.buttonMarkGoto.click()
    qtbot.waitUntil(
        lambda: ctx.stage.status.position_um == pytest.approx(200.0, abs=0.03), timeout=5000
    )
    panel.ui.buttonMarkDelete.click()
    assert ctx.session.marks == [] and panel.ui.listMarks.count() == 0


def test_exposure_edit_is_applied_and_read_back(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.cameraPanel
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        panel.ui.spinExposure.setValue(5.0)
    assert ctx.camera.settings.exposure_ms == pytest.approx(5.0)
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        panel.ui.checkFrameRate.setChecked(True)
    assert ctx.camera.settings.frame_rate_fps is not None


def test_roi_apply_and_reset(qtbot, connected):
    ctx = connected.context
    panel = connected.ui.cameraPanel
    ctx.session.set_roi(Roi(100, 100, 371, 355))
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        panel.ui.buttonRoiApply.click()
    roi = ctx.camera.settings.roi
    assert roi.x0 % 16 == 0 and roi.width % 16 == 0
    assert "x = 96" in panel.ui.valueRoi.text()
    qtbot.waitUntil(lambda: connected.tabs["live"].ui.cameraView._roi_shown == roi, timeout=5000)
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        panel.ui.buttonRoiReset.click()
    assert ctx.camera.settings.roi == Roi(0, 0, 1279, 1023)
    assert ctx.session.roi is None


def test_auto_exposure_targets_70_percent(qtbot, connected):
    ctx = connected.context
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        ctx.camera.set_exposure_ms(30.0)  # saturated
    with qtbot.waitSignal(ctx.camera.auto_exposure_finished, timeout=20_000) as blocker:
        connected.ui.cameraPanel.ui.buttonAutoExposure.click()
    exposure, converged = blocker.args
    assert converged and 1.0 < exposure < 8.0
    qtbot.waitUntil(
        lambda: ctx.camera.settings.exposure_ms == pytest.approx(exposure), timeout=3000
    )
    frame_max = []
    ctx.camera.frame_ready.connect(lambda f: frame_max.append(int(np.percentile(f.image, 99.9))))
    qtbot.waitUntil(lambda: len(frame_max) >= 2, timeout=4000)
    assert 0.6 * 1023 < frame_max[-1] < 0.8 * 1023


def test_saturation_readout_warns(qtbot, connected):
    ctx = connected.context
    with qtbot.waitSignal(ctx.camera.settings_changed, timeout=5000):
        ctx.camera.apply(CameraSettings(exposure_ms=40.0))
    qtbot.waitUntil(
        lambda: (
            connected.ui.cameraPanel.ui.valueSaturation.styleSheet() != ""
            and not connected.ui.cameraPanel.ui.valueSaturation.text().startswith("0.00")
        ),
        timeout=6000,
    )


def test_fringe_trace_filled_for_picked_pixel(qtbot, connected):
    ctx = connected.context
    ctx.session.set_pixel((640, 512))
    with qtbot.waitSignal(
        ctx.live.trace_updated, timeout=6000, check_params_cb=lambda t, c, z: len(t) > 3
    ):
        pass
    t, contrast, z = ctx.live.tracker.trace(0.0)
    assert len(t) > 3 and np.all(np.isfinite(contrast))


def test_tab_registry_extension_does_not_touch_main_window(qtbot, config):
    from oct_ui.ui.windows.main_window import MainWindow

    @TabRegistry.register
    class ExtraTab(TabBase):
        tab_id = "extra"
        title_key = "tabs.live"
        order = 99

    try:
        win = MainWindow(config, simulate=True, persist=False)
        qtbot.addWidget(win)
        assert "extra" in win.tabs and win.ui.tabWidget.count() == 6
        win.close()
    finally:
        TabRegistry._tabs.remove(ExtraTab)


def test_close_while_connected_stops_threads(qtbot, config):
    from oct_ui.ui.windows.main_window import MainWindow

    win = MainWindow(config, simulate=True, persist=False)
    qtbot.addWidget(win)
    win.show()
    with qtbot.waitSignal(win.context.camera.frame_ready, timeout=10_000):
        win.ui.actionConnect.trigger()
    win.close()
    assert win.context.connection.state == "disconnected"
    assert win.context.camera.worker is None and win.context.stage.worker is None


def test_side_docks_never_need_horizontal_scrolling(qtbot, window):
    window.resize(window.minimumSizeHint())  # the smallest window the layout allows
    qtbot.wait(50)
    for dock, scroll in (
        (window.ui.dockControls, window.ui.scrollControls),
        (window.ui.dockScan, window.ui.scrollScan),
    ):
        assert dock.isVisible()
        assert not scroll.horizontalScrollBar().isVisible()
        assert scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert dock.width() >= scroll.widget().minimumSizeHint().width()
        assert scroll.viewport().width() >= scroll.widget().minimumSizeHint().width()
        assert dock.minimumWidth() <= 400  # reasonable minimum for the side columns


def test_scan_and_control_docks_can_be_collapsed(qtbot, window):
    ui = window.ui
    assert ui.actionToggleScan.text() == "Scan-Panel" and ui.actionToggleScan.isChecked()
    ui.actionToggleScan.setChecked(False)
    assert not ui.dockScan.isVisible() and ui.dockControls.isVisible()
    ui.dockScan.show()  # the dock's own show/close keeps the toolbar action in sync
    assert ui.actionToggleScan.isChecked()
    ui.dockScan.close()
    assert not ui.actionToggleScan.isChecked()
    ui.actionToggleScan.setChecked(True)
    assert ui.dockScan.isVisible()
    ui.actionToggleControls.setChecked(False)
    assert not ui.dockControls.isVisible()
    ui.actionToggleControls.setChecked(True)
    assert ui.dockControls.isVisible()


def test_window_layout_is_persisted(qtbot, config, tmp_path):
    from PySide6.QtCore import QSettings

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path))
    try:
        first = MainWindow(config, simulate=True, persist=False)
        qtbot.addWidget(first)
        first.show()
        first.ui.actionToggleScan.setChecked(False)
        first.resize(1700, 900)
        first._save_layout()
        first.close()
        second = MainWindow(config, simulate=True, persist=False)
        qtbot.addWidget(second)
        second._restore_layout()
        second.show()
        assert not second.ui.dockScan.isVisible() and second.ui.dockControls.isVisible()
        assert not second.ui.actionToggleScan.isChecked()
    finally:
        QSettings.setDefaultFormat(QSettings.Format.NativeFormat)
