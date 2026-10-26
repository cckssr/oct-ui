"""Live tab fringe finder: every-frame tracking and the automatic search."""

from __future__ import annotations

import time

import numpy as np
import pytest
from PySide6.QtCore import QTimer
from ui_helpers import home

from oct_ui.core.models import Roi
from oct_ui.infrastructure.config import load_config

SURFACE_UM = 12_000.0
SIM = {
    "simulation": {"home_duration_s": 0.15, "accel_um_s2": 1e6},
    "stage": {"max_velocity_um_s": 100_000.0},
    "scan": {"positioning_velocity_um_s": 100_000.0},
    "fringe_search": {"fps_cap": 2000.0, "fine_step_um": 0.1, "fine_half_range_um": 10.0},
}
SMALL_ROI = Roi(640, 504, 655, 519)


@pytest.fixture
def config():
    return load_config(overrides=SIM)


@pytest.fixture
def ready(qtbot, connected):
    ctx = connected.context
    home(qtbot, ctx)
    ctx.session.set_pixel((640, 512))
    ctx.stage.worker.set_velocity(100_000.0)
    return connected


def _move(qtbot, ctx, z_um: float) -> None:
    ctx.stage.move_to(z_um)
    qtbot.waitUntil(
        lambda: (
            ctx.stage.status is not None
            and not ctx.stage.status.is_moving
            and abs(ctx.stage.status.position_um - z_um) < 1.0
        ),
        timeout=8000,
    )
    qtbot.wait(150)


def _search(qtbot, window, timeout=40_000):
    ctx = window.context
    with qtbot.waitSignal(ctx.live.search_finished, timeout=timeout) as blocker:
        window.tabs["live"].ui.buttonFringeSearch.click()
    return blocker.args[0]


def test_fringe_finder_has_german_strings_and_defaults(window):
    ui = window.tabs["live"].ui
    assert ui.groupFringe.title() == "Fringe-Finder"
    assert ui.buttonFringeSearch.text() == "Interferenz suchen"
    assert ui.buttonStoreZero.text() == "Als Nullpunkt speichern"
    assert ui.spinSearchRange.value() == 500.0 and ui.spinSearchRange.suffix() == " µm"
    assert not ui.buttonFringeSearch.isEnabled()  # not connected
    assert not ui.buttonFringeAbort.isEnabled() and not ui.buttonStoreZero.isEnabled()


def test_every_frame_is_tracked_on_the_camera_thread_for_any_roi(qtbot, ready):
    ctx = ready.context
    assert ctx.live.tracking  # full sensor, pixel picked: the monitor sees every frame
    displayed = []
    ctx.camera.frame_ready.connect(displayed.append)
    with qtbot.waitSignal(ctx.live.tracking_changed, timeout=5000):
        ctx.camera.set_roi(SMALL_ROI)
        # the pixel stays inside the new ROI: tracking stays on (no signal), so force a check
        ctx.session.set_pixel((100, 100))  # outside the ROI -> off
    assert not ctx.live.tracking
    with qtbot.waitSignal(ctx.live.tracking_changed, timeout=5000):
        ctx.session.set_pixel((645, 510))
    assert ctx.live.tracking
    qtbot.waitUntil(lambda: ctx.camera.settings.roi.width <= 32, timeout=3000)
    ctx.live.tracker.reset()
    displayed.clear()
    qtbot.wait(800)
    t, contrast, z = ctx.live.tracker.trace(time.perf_counter(), 1.0)
    # the tracker is fed at ~100 points/s (decimated trace of every frame), the display at 25 Hz
    assert len(contrast) > 2 * max(len(displayed), 1) and len(contrast) > 40
    assert (t >= -1.0 - 1e-6).all() and (t <= 0.0).all()
    assert abs(z - ctx.stage.status.position_um).max() < 1.0  # stage position of every frame
    with qtbot.waitSignal(ctx.live.tracking_changed, timeout=5000):
        ctx.session.set_pixel(None)  # clearing the pixel stops the tracking
    assert not ctx.live.tracking


def test_search_without_a_pixel_is_refused_with_a_message(qtbot, connected):
    ctx = connected.context
    home(qtbot, ctx)
    ctx.session.set_pixel(None)
    messages = []
    ctx.session.message.connect(lambda level, text: messages.append(text))
    assert not ctx.live.start_search(500.0)
    assert any("Pixel" in m for m in messages)
    assert not ctx.scan.is_busy


def test_automatic_search_finds_the_surface_and_stores_the_mark(qtbot, ready):
    ctx, ui = ready.context, ready.tabs["live"].ui
    _move(qtbot, ctx, SURFACE_UM - 300.0)
    locked = []
    ctx.scan.state_changed.connect(
        lambda state: locked.append((state, ctx.stage.locked, ctx.camera.locked))
    )
    progress = []
    ctx.scan.progress.connect(lambda f, n, p, phase: progress.append(phase))
    result = _search(qtbot, ready)
    assert result.found and abs(result.position_um - SURFACE_UM) < 0.5
    assert abs(result.start_um - (SURFACE_UM - 300.0)) < 1.0
    # manual controls are locked while it runs and released afterwards
    assert locked[0] == ("searching", True, True) and locked[-1] == ("idle", False, False)
    assert {"search_coarse", "search_fine"} <= set(progress)
    assert "gefunden" in ui.valueSearch.text() and "12000" in ui.valueSearch.text().replace(" ", "")
    assert ui.progressSearch.value() == 100
    assert ui.fringePlot._overlay_line.isVisible()
    # the stage was left at the maximum, the offered mark stores that position
    qtbot.waitUntil(lambda: not ctx.stage.status.is_moving, timeout=5000)
    assert abs(ctx.stage.status.position_um - result.position_um) < 0.5
    assert ui.buttonStoreZero.isEnabled() and ui.buttonFringeSearch.isEnabled()
    ui.buttonStoreZero.click()
    marks = {m.name: m.position_um for m in ctx.session.marks}
    assert marks["Nullpunkt (OPD = 0)"] == pytest.approx(result.position_um)
    # live mode is back (full frame) and the fringe plot overlay goes with the pixel
    qtbot.waitUntil(lambda: ctx.camera.settings.roi.width == 1280, timeout=5000)
    ctx.session.set_pixel((100, 100))
    assert not ui.fringePlot._overlay_line.isVisible() and not ui.buttonStoreZero.isEnabled()


def test_automatic_search_without_fringes_reports_it(qtbot, ready):
    ctx, ui = ready.context, ready.tabs["live"].ui
    _move(qtbot, ctx, 6000.0)
    ui.spinSearchRange.setValue(60.0)
    result = _search(qtbot, ready)
    assert not result.found
    assert "Keine Interferenz" in ui.valueSearch.text()
    assert not ui.buttonStoreZero.isEnabled() and not ctx.live.store_zero_mark()
    assert not ctx.session.marks
    assert result.fine is None and np.isnan(result.position_um)
    qtbot.waitUntil(lambda: not ctx.stage.status.is_moving, timeout=5000)
    assert abs(ctx.stage.status.position_um - 6000.0) < 1.5  # back at the start


def test_search_can_be_aborted(qtbot, ready):
    ctx, ui = ready.context, ready.tabs["live"].ui
    _move(qtbot, ctx, SURFACE_UM - 300.0)
    QTimer.singleShot(400, ui.buttonFringeAbort.click)
    result = _search(qtbot, ready)
    assert result.aborted and not result.found
    assert "abgebrochen" in ui.valueSearch.text()
    assert not ctx.scan.is_busy and not ctx.stage.locked
    qtbot.waitUntil(lambda: not ctx.stage.status.is_moving, timeout=5000)
    assert not ui.buttonStoreZero.isEnabled()
