"""The GUI event loop stays responsive while the fringe tracker runs on a picked pixel, with
the full frame at the real camera's ~165 fps and with a tiny ROI at kilohertz rates."""

from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QTimer

from oct_ui.core.models import Roi
from oct_ui.infrastructure.config import load_config

SMALL_ROI = Roi(640, 504, 655, 519)
SECONDS = 1.5
TICK_MS = 20  # a 50 Hz probe timer
MAX_GAP_S = 0.1


@pytest.fixture
def config():
    return load_config(overrides={"simulation": {"home_duration_s": 0.15, "large_roi_fps": 165.0}})


class Probe:
    """Measures the gaps between ticks of a 50 Hz timer and the frames queued to the GUI."""

    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self.gaps: list[float] = []
        self.max_in_flight = 0
        self.frames = self.values = self.traces = 0
        self._last = time.perf_counter()
        self.timer = QTimer()
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self._tick)
        ctx.camera.frame_ready.connect(self._on_frame)
        ctx.live.pixel_value_updated.connect(self._on_value)
        ctx.live.trace_updated.connect(self._on_trace)

    def _on_frame(self, _f) -> None:
        self.frames += 1

    def _on_value(self, *_a) -> None:
        self.values += 1

    def _on_trace(self, *_a) -> None:
        self.traces += 1

    def _tick(self) -> None:
        now = time.perf_counter()
        self.gaps.append(now - self._last)
        self._last = now
        self.max_in_flight = max(self.max_in_flight, self.ctx.camera.worker.frames_in_flight)

    def run(self, qtbot, seconds: float = SECONDS) -> None:
        version = self.ctx.live.tracker.version
        self._last = time.perf_counter()
        self.timer.start()
        qtbot.wait(int(seconds * 1000))
        self.timer.stop()
        self.tracked = self.ctx.live.tracker.version - version
        self.seconds = seconds


def _check(probe: Probe, min_tracked: int) -> None:
    assert len(probe.gaps) > 20
    assert max(probe.gaps) < MAX_GAP_S, f"event loop stalled for {max(probe.gaps) * 1e3:.0f} ms"
    assert probe.max_in_flight <= 1  # no queue of display frames towards the GUI
    assert probe.tracked >= min_tracked  # every camera frame fed the tracker ...
    limit = probe.seconds * 25 + 3  # ... but the GUI got coalesced updates only
    assert probe.frames <= limit
    assert 3 < probe.values <= limit
    assert 3 < probe.traces <= probe.seconds * 25 / 2


def test_full_frame_at_165_fps_with_a_picked_pixel(qtbot, connected):
    ctx = connected.context
    ctx.session.set_pixel((640, 512))
    assert ctx.live.tracking and ctx.camera.settings.roi.width == 1280
    qtbot.wait(300)
    probe = Probe(ctx)
    probe.run(qtbot)
    _check(probe, min_tracked=int(0.5 * 165 * SECONDS))
    assert ctx.live.tracker.last_contrast is not None


def test_small_roi_at_kilohertz_rates_with_a_picked_pixel(qtbot, connected):
    ctx = connected.context
    ctx.camera.set_roi(SMALL_ROI)
    qtbot.waitUntil(lambda: ctx.camera.settings.roi.width <= 32, timeout=4000)
    ctx.session.set_pixel((645, 510))
    assert ctx.live.tracking
    qtbot.wait(300)
    probe = Probe(ctx)
    probe.run(qtbot)
    _check(probe, min_tracked=int(0.1 * 1000 * SECONDS))


def test_picking_a_pixel_does_not_stall_the_event_loop(qtbot, connected):
    """The moment of picking (reset, first values, first plots) is cheap as well."""
    ctx = connected.context
    probe = Probe(ctx)
    probe.timer.start()
    qtbot.wait(300)
    ctx.session.set_pixel((640, 512))
    qtbot.wait(1200)
    probe.timer.stop()
    assert max(probe.gaps) < MAX_GAP_S


def test_a_slow_gui_gets_the_latest_values_not_a_backlog(qtbot, connected):
    """A 80 ms handler on the frame signal must not make the camera thread's frames pile up."""
    ctx = connected.context
    ctx.session.set_pixel((640, 512))
    worker = ctx.camera.worker
    handled: list[int] = []

    def slow(frame) -> None:
        time.sleep(0.08)
        handled.append(frame.frame_count)

    ctx.camera.frame_ready.connect(slow)
    worst = 0
    t_end = time.perf_counter() + 1.5
    while time.perf_counter() < t_end:
        qtbot.wait(10)
        worst = max(worst, worker.frames_in_flight)
    ctx.camera.frame_ready.disconnect(slow)
    n = len(handled)
    qtbot.wait(300)  # nothing is left in the queue: no more slow handler calls than before
    assert worst <= 1
    assert len(handled) <= n + 1
    assert n <= 1.5 / 0.08 + 3
