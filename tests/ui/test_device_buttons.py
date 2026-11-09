"""Connect / disconnect button per device in the devices panel, and the stage type shown."""

from __future__ import annotations

import dataclasses

from oct_ui.infrastructure.devices.discovery import DeviceSet
from oct_ui.infrastructure.mocks import SimulationBench


def test_buttons_connect_and_disconnect_each_device_on_its_own(qtbot, window):
    ctx, ui = window.context, window.ui.devicesPanel.ui
    assert ui.buttonCameraConnect.text() == "Verbinden"
    assert ui.buttonStageConnect.text() == "Verbinden"

    ui.buttonStageConnect.click()  # only the stage
    qtbot.waitUntil(lambda: ctx.connection.device_states["stage"] == "connected", timeout=5000)
    assert ctx.stage.is_attached and not ctx.camera.is_attached
    assert ctx.connection.device_states["camera"] == "disconnected"
    assert ui.ledCamera.state == "off"
    assert ui.buttonStageConnect.text() == "Trennen"
    assert ui.buttonCameraConnect.text() == "Verbinden"

    ui.buttonCameraConnect.click()
    qtbot.waitUntil(lambda: ctx.connection.device_states["camera"] == "connected", timeout=5000)
    assert ctx.camera.is_attached and ctx.connection.state == "connected"

    ui.buttonCameraConnect.click()  # disconnects the camera, the stage keeps running
    assert not ctx.camera.is_attached and ctx.stage.is_attached
    assert ui.ledCamera.state == "off" and ui.ledStage.state == "ok"
    assert ctx.connection.state == "connected"
    assert ctx.connection.devices is not None

    ui.buttonStageConnect.click()
    assert not ctx.stage.is_attached
    assert ctx.connection.state == "disconnected"
    assert ctx.connection.devices is None


def test_camera_can_be_reconnected_after_disconnecting_it_alone(qtbot, connected):
    ctx, ui = connected.context, connected.ui.devicesPanel.ui
    ui.buttonCameraConnect.click()
    assert not ctx.camera.is_attached
    ui.buttonCameraConnect.click()
    qtbot.waitUntil(lambda: ctx.camera.is_attached, timeout=5000)
    with qtbot.waitSignal(ctx.camera.frame_ready, timeout=10_000):  # frames flow again
        pass
    assert ui.ledCamera.state == "ok"


def test_connected_stage_shows_its_type(qtbot, connected):
    ui = connected.ui.devicesPanel.ui
    assert ui.valueStageState.text() == "Verbunden (MTS25/M-Z8)"
    assert ui.valueCameraState.text().startswith("Verbunden (")


def test_toolbar_actions_follow_the_individual_devices(qtbot, window):
    ctx, ui = window.context, window.ui
    assert ui.actionConnect.isEnabled() and not ui.actionDisconnect.isEnabled()
    window.ui.devicesPanel.ui.buttonStageConnect.click()
    qtbot.waitUntil(lambda: ctx.connection.device_states["stage"] == "connected", timeout=5000)
    assert ui.actionConnect.isEnabled() and ui.actionDisconnect.isEnabled()
    assert not ui.actionSimulation.isEnabled()
    ui.actionConnect.trigger()  # the missing camera only
    qtbot.waitUntil(lambda: ctx.connection.device_states["camera"] == "connected", timeout=5000)
    assert not ui.actionConnect.isEnabled()


def test_a_failed_device_can_be_retried_with_its_button(qtbot, window):
    bench = SimulationBench()
    cam, st = bench.make_camera(), bench.make_stage()
    real_open = cam.open

    def fail() -> None:
        raise OSError("device busy")

    cam.open = fail
    ctx, ui = window.context, window.ui.devicesPanel.ui
    ctx.connection._factory = lambda _cfg, _sim: DeviceSet(cam, st, True, bench)
    window.ui.actionConnect.trigger()
    qtbot.waitUntil(lambda: ctx.connection.device_states["camera"] == "error", timeout=5000)
    assert ui.buttonCameraConnect.isEnabled() and ui.buttonCameraConnect.text() == "Verbinden"

    cam.open = real_open
    ui.buttonCameraConnect.click()
    qtbot.waitUntil(lambda: ctx.connection.device_states["camera"] == "connected", timeout=5000)
    assert ctx.camera.is_attached and ctx.stage.is_attached


def test_buttons_are_disabled_while_a_scan_runs(window):
    panel = window.ui.devicesPanel
    panel.set_device_state("camera", "ok", "Verbunden")
    assert panel.ui.buttonCameraConnect.isEnabled()
    panel.set_locked(True)
    assert not panel.ui.buttonCameraConnect.isEnabled()
    panel.set_locked(False)
    assert panel.ui.buttonCameraConnect.isEnabled()


def test_stage_travel_follows_the_stage_type(qtbot, connected):
    ui = connected.ui
    assert ui.stagePanel.ui.spinTarget.maximum() == 25_000.0
    connected.context.stage.travel_changed.emit(0.0, 50_000.0)
    assert ui.stagePanel.ui.spinTarget.maximum() == 50_000.0
    assert ui.scanPanel.ui.spinEnd.maximum() == 50_000.0


def test_scan_plan_uses_the_travel_of_the_stage(qtbot, connected):
    scan = connected.context.scan
    assert scan.travel_max_um() == 25_000.0
    scan._stage._on_status(
        dataclasses.replace(connected.context.stage.status, min_um=0.0, max_um=50_000.0)
    )
    assert scan.travel_max_um() == 50_000.0
    assert connected.ui.stagePanel.ui.spinTarget.maximum() == 50_000.0


def test_lost_stage_connection_shows_a_clean_message(qtbot, connected):
    ctx, ui = connected.context, connected.ui.devicesPanel.ui
    messages = []
    ctx.connection.message.connect(lambda level, text: messages.append((level, text)))
    raw = "KDC101 get_status failed: UsbError: [Errno 19] No such device"
    ctx.stage.failed.emit(raw)
    assert ui.ledStage.state == "error"
    errors = [text for level, text in messages if level == "error"]
    assert errors and "Verbindung zur Stage ist abgebrochen" in errors[-1]
    assert "Errno" not in errors[-1] and "UsbError" not in errors[-1]  # raw detail goes to the log
