"""The exposure of the camera panel and of the scan panel is one value, and a burst of edits
(arrow keys, shortcuts) reaches the camera as the latest value only, without jumping back."""

from __future__ import annotations

import pytest

from oct_ui.core.models import CameraSettings


def _spy_apply(camera_controller) -> list[float]:
    """Exposures of all requests that reach the camera worker."""
    sent: list[float] = []
    worker = camera_controller.worker
    original = worker.apply_settings

    def spy(settings):
        sent.append(settings.exposure_ms)
        return original(settings)

    worker.apply_settings = spy
    return sent


def test_camera_panel_edit_shows_up_in_the_scan_panel(qtbot, connected):
    ctx, ui = connected.context, connected.ui
    ui.cameraPanel.ui.spinExposure.setValue(5.0)
    qtbot.waitUntil(
        lambda: ui.scanPanel.ui.spinExposure.value() == pytest.approx(5.0), timeout=5000
    )
    assert ctx.camera.settings.exposure_ms == pytest.approx(5.0)


def test_scan_panel_edit_drives_the_camera_and_the_camera_panel(qtbot, connected):
    ctx, ui = connected.context, connected.ui
    ui.scanPanel.ui.spinExposure.setValue(2.0)
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(2.0), timeout=5000)
    qtbot.waitUntil(lambda: ui.cameraPanel.ui.spinExposure.value() == pytest.approx(2.0))
    assert ctx.scan.plan is not None  # the plan was recomputed with the new exposure
    assert ctx.scan.settings().exposure_ms == pytest.approx(2.0)


def test_a_burst_of_edits_is_applied_once_per_settled_value(qtbot, connected):
    ctx, panel = connected.context, connected.ui.cameraPanel
    sent = _spy_apply(ctx.camera)
    shown: list[float] = []
    ctx.camera.settings_changed.connect(lambda s: shown.append(s.exposure_ms))
    start = panel.ui.spinExposure.value()
    for _ in range(25):  # like holding the arrow key
        panel.scale_exposure(1.1)
    expected = panel.ui.spinExposure.value()
    assert expected > 2 * start
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(expected, abs=0.01))
    qtbot.wait(150)
    assert len(sent) == 1  # the debounce sends the final value only
    assert panel.ui.spinExposure.value() == pytest.approx(expected)  # nothing jumped back
    assert all(value == pytest.approx(expected, abs=0.01) for value in shown)


def test_requests_during_an_apply_collapse_to_the_latest_and_never_publish_old_values(
    qtbot, connected
):
    ctx = connected.context
    sent = _spy_apply(ctx.camera)
    shown: list[float] = []
    ctx.camera.settings_changed.connect(lambda s: shown.append(s.exposure_ms))
    for value in (1.0, 2.0, 3.0, 4.0):
        ctx.camera.set_exposure_ms(value)
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(4.0), timeout=5000)
    qtbot.wait(100)
    assert sent == [1.0, 4.0]  # first request in flight, then only the latest
    assert shown == [pytest.approx(4.0)]  # the reply to 1.0 is never shown
    assert ctx.camera.requested_settings.exposure_ms == pytest.approx(4.0)


def test_an_edit_that_is_waiting_is_not_overwritten_by_a_camera_reply(qtbot, connected):
    ctx, scan_ui = connected.context, connected.ui.scanPanel.ui
    scan_ui.spinExposure.setValue(4.0)  # debounce running
    ctx.scan._on_camera_settings(CameraSettings(exposure_ms=1.0))  # reply to an older request
    assert scan_ui.spinExposure.value() == pytest.approx(4.0)
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(4.0), timeout=5000)


def test_loading_a_preset_sets_the_camera_exposure(qtbot, connected, tmp_path):
    ctx, scan_ui = connected.context, connected.ui.scanPanel.ui
    scan_ui.spinExposure.setValue(0.8)
    path = ctx.scan.save_preset(tmp_path / "preset.json")
    ctx.camera.set_exposure_ms(6.0)
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(6.0), timeout=5000)
    ctx.scan.load_preset(path)
    qtbot.waitUntil(lambda: ctx.camera.settings.exposure_ms == pytest.approx(0.8), timeout=5000)
    assert scan_ui.spinExposure.value() == pytest.approx(0.8)
    assert connected.ui.cameraPanel.ui.spinExposure.value() == pytest.approx(0.8)


def test_the_exposure_is_shared_before_the_camera_is_connected(window):
    window.ui.scanPanel.ui.spinExposure.setValue(1.5)
    cam_ui = window.ui.cameraPanel.ui
    assert cam_ui.spinExposure.value() == pytest.approx(3.0)  # nothing to follow without a camera
    assert window.ui.scanPanel.ui.spinExposure.value() == pytest.approx(1.5)
