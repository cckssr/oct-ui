"""Mock Kiralux CS135MU: frames rendered from the shared world, paced in real time."""

from __future__ import annotations

import dataclasses
import math
import random
import threading
import time
from collections import deque
from typing import TYPE_CHECKING, Any

from oct_ui.core.models import (
    CameraFrame,
    CameraInfo,
    CameraSettings,
    Roi,
)
from oct_ui.infrastructure.devices.base import DeviceError
from oct_ui.infrastructure.mocks.render import render_fast

if TYPE_CHECKING:
    from oct_ui.infrastructure.mocks.bench import SimulationBench

_SENSOR_W, _SENSOR_H = 1280, 1024
_ROW_TIME_S = 5.87e-6  # 1024 rows -> ~6.06 ms readout -> 165 fps
_READOUT_OVERHEAD_S = 50e-6
_EXPOSURE_RANGE_MS = (0.02, 1000.0)
_EXPOSURE_STEP_MS = 0.01
_WIDTH_QUANTUM = 16
_HEIGHT_QUANTUM = 2
_MIN_ROWS = 4
_BUFFER_FRAMES = 4
_MIN_BUFFER_S = 0.05  # USB/driver buffering tolerance before frames are lost
_GAIN_RANGE_DB = (0.0, 24.0)


class MockCamera:
    """Implements :class:`oct_ui.infrastructure.devices.base.CameraDevice`.

    The camera timestamp is the camera clock at exposure start:
    ``cam_ns = clock_offset_ns + (host_ns - clock_ref_ns) * (1 + clock_drift_ppm * 1e-6)``
    (ground truth in :attr:`clock_params`); frames reach the host after a small positive,
    jittery USB latency. ``truth`` records ``(frame_count, exposure_mid_host_ns, z_true_um)``.
    """

    def __init__(
        self,
        bench: SimulationBench,
        *,
        clock_offset_ns: float = 1.5e12,
        clock_drift_ppm: float = 12.0,
        latency_ms: float = 0.4,
        max_fps: float = 3000.0,
        large_roi_fps: float = 40.0,
        missed_frame_prob: float = 0.0,
        trigger_latency_us: float = 20.0,
    ) -> None:
        self._bench = bench
        self._kin = bench.kinematics
        self._link = bench.trigger
        self._rng = bench.rng
        self.clock_offset_ns = clock_offset_ns
        self.clock_drift_ppm = clock_drift_ppm
        self.latency_s = latency_ms * 1e-3
        self.max_fps = max_fps
        self.large_roi_fps = large_roi_fps
        self.missed_frame_prob = missed_frame_prob
        self.trigger_latency_s = trigger_latency_us * 1e-6
        self._lock = threading.RLock()
        self._open = False
        self._running = False
        self._clock_ref_ns = time.perf_counter_ns()
        self._settings = CameraSettings(
            exposure_ms=3.0, roi=Roi(0, 0, _SENSOR_W - 1, _SENSOR_H - 1)
        )
        self._frames_limit = 0
        self._reset_stream()
        self.truth: deque[tuple[int, int, float]] = deque(maxlen=200_000)

    # ---- static info ------------------------------------------------------------------
    @property
    def info(self) -> CameraInfo:
        return CameraInfo("CS135MU (Simulation)", "SIM0001", _SENSOR_W, _SENSOR_H, 10, True)

    @property
    def clock_params(self) -> tuple[float, float, int]:
        """Ground truth ``(offset_ns, drift_ppm, ref_host_ns)`` of the camera clock."""
        return (self.clock_offset_ns, self.clock_drift_ppm, self._clock_ref_ns)

    def camera_clock_ns(self, host_ns: float) -> float:
        return self.clock_offset_ns + (host_ns - self._clock_ref_ns) * (
            1.0 + self.clock_drift_ppm * 1e-6
        )

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def settings(self) -> CameraSettings:
        return self._settings

    def open(self) -> None:
        self._open = True
        self._clock_ref_ns = time.perf_counter_ns()

    def close(self) -> None:
        self.stop()
        self._open = False

    # ---- settings ---------------------------------------------------------------------
    def _snap_roi(self, roi: Roi | None) -> Roi:
        if roi is None:
            return Roi(0, 0, _SENSOR_W - 1, _SENSOR_H - 1)
        x0 = max(0, min(roi.x0, _SENSOR_W - _WIDTH_QUANTUM)) // _WIDTH_QUANTUM * _WIDTH_QUANTUM
        width = max(_WIDTH_QUANTUM, math.ceil((roi.x1 - x0 + 1) / _WIDTH_QUANTUM) * _WIDTH_QUANTUM)
        width = min(width, _SENSOR_W - x0)
        y0 = max(0, min(roi.y0, _SENSOR_H - _MIN_ROWS)) // _HEIGHT_QUANTUM * _HEIGHT_QUANTUM
        height = max(_MIN_ROWS, math.ceil((roi.y1 - y0 + 1) / _HEIGHT_QUANTUM) * _HEIGHT_QUANTUM)
        height = min(height, _SENSOR_H - y0)
        return Roi(x0, y0, x0 + width - 1, y0 + height - 1)

    @staticmethod
    def _readout_s(roi: Roi) -> float:
        return _READOUT_OVERHEAD_S + roi.height * _ROW_TIME_S

    def exposure_range_ms(self) -> tuple[float, float]:
        return _EXPOSURE_RANGE_MS

    def max_frame_rate_fps(self) -> float:
        s = self._settings
        return 1.0 / max(self._readout_s(s.roi), s.exposure_ms * 1e-3)

    def apply(self, settings: CameraSettings) -> CameraSettings:
        with self._lock:
            roi = self._snap_roi(settings.roi)
            lo, hi = _EXPOSURE_RANGE_MS
            snapped = round(settings.exposure_ms / _EXPOSURE_STEP_MS) * _EXPOSURE_STEP_MS
            exposure = min(max(snapped, lo), hi)
            gain = min(max(round(settings.gain_db, 1), _GAIN_RANGE_DB[0]), _GAIN_RANGE_DB[1])
            actual = dataclasses.replace(
                settings, roi=roi, exposure_ms=exposure, gain_db=gain, frame_rate_fps=None
            )
            self._settings = actual
            fps = settings.frame_rate_fps
            if fps is not None:
                fps = min(max(fps, 0.1), self.max_frame_rate_fps())
            self._settings = dataclasses.replace(actual, frame_rate_fps=fps)
            self._schedule_from_now()
            return self._settings

    # ---- streaming --------------------------------------------------------------------
    def _reset_stream(self) -> None:
        self._frame_count = 0
        self._complete = 0
        self._missed = 0
        self._dropped = 0
        self._ignored_triggers = 0
        self._first_t: float | None = None
        self._last_t: float | None = None
        self._t_next = 0.0
        self._cursor = 0
        self._last_trigger_t = -1.0

    def _period_s(self) -> float:
        s = self._settings
        period = max(self._readout_s(s.roi), s.exposure_ms * 1e-3, 1.0 / self.max_fps)
        if s.roi.width * s.roi.height > 400_000:
            period = max(period, 1.0 / self.large_roi_fps)
        if s.frame_rate_fps:
            period = max(period, 1.0 / s.frame_rate_fps)
        return period

    def _schedule_from_now(self) -> None:
        self._t_next = time.perf_counter() + 1e-3

    def start(self, frames: int = 0) -> None:
        if not self._open:
            raise DeviceError("camera is not open")
        with self._lock:
            if self._running:
                return
            self._reset_stream()
            self.truth.clear()
            self._frames_limit = max(0, int(frames))
            self._cursor = self._link.total() if self._settings.hw_trigger else 0
            self._schedule_from_now()
            self._running = True

    def stop(self) -> None:
        with self._lock:
            self._running = False

    @property
    def stream_stats(self) -> dict[str, Any]:
        with self._lock:
            fps = None
            if self._first_t is not None and self._last_t is not None and self._complete > 1:
                fps = (self._complete - 1) / max(self._last_t - self._first_t, 1e-9)
            return {
                "frames_complete": self._complete,
                "frames_missed": self._missed,
                "frames_truncated": 0,
                "frames_dropped_by_consumer": self._dropped,
                "read_errors": 0,
                "measured_frame_rate_fps": fps,
                "triggers_ignored": self._ignored_triggers,
            }

    def read_frame(self, timeout_s: float = 0.5) -> CameraFrame | None:
        deadline = time.perf_counter() + timeout_s
        with self._lock:
            running = self._running
        if not running:
            time.sleep(min(timeout_s, 0.02))
            return None
        if self._settings.hw_trigger:
            return self._read_triggered(deadline)
        return self._read_free_running(deadline)

    @staticmethod
    def _sleep_until(t: float, deadline: float) -> bool:
        """Sleep until ``t`` (perf_counter s); False if the deadline comes first."""
        target = min(t, deadline)
        while True:
            remaining = target - time.perf_counter()
            if remaining <= 0:
                break
            time.sleep(min(remaining, 0.005) if remaining > 3e-4 else 0)
        return t <= deadline

    def _read_free_running(self, deadline: float) -> CameraFrame | None:
        with self._lock:
            s = self._settings
            period = self._period_s()
            exposure_s = s.exposure_ms * 1e-3
            now = time.perf_counter()
            # consumer too slow: the (small) frame buffer overflows, whole frames are lost
            lag = now - (self._t_next + exposure_s + self._readout_s(s.roi))
            slack = max(_BUFFER_FRAMES * period, _MIN_BUFFER_S)
            if lag > slack:
                skipped = int((lag - slack) / period) + 1
                self._t_next += skipped * period
                self._frame_count += skipped
                self._dropped += skipped
            if self.missed_frame_prob and random.random() < self.missed_frame_prob:
                self._t_next += period
                self._frame_count += 1
                self._missed += 1
            t_start = self._t_next
            deliver = (
                t_start
                + exposure_s
                + self._readout_s(s.roi)
                + self.latency_s * random.uniform(0.5, 2.0)
            )
        if not self._sleep_until(deliver, deadline):
            return None
        with self._lock:
            if not self._running or self._settings is not s or self._t_next != t_start:
                return None  # reconfigured while waiting
            self._t_next = t_start + period
            return self._make_frame(t_start)

    def _read_triggered(self, deadline: float) -> CameraFrame | None:
        s = self._settings
        frame_time = max(self._readout_s(s.roi), s.exposure_ms * 1e-3)
        while True:
            with self._lock:
                cursor = self._cursor
            t_pulse = self._link.time_of(cursor)
            if t_pulse is None:
                if time.perf_counter() >= deadline:
                    return None
                time.sleep(min(0.002, max(deadline - time.perf_counter(), 0.0)))
                continue
            if not self._sleep_until(t_pulse, deadline):
                return None
            if self._link.time_of(cursor) != t_pulse:
                continue  # trajectory changed, pulse list was rebuilt
            with self._lock:
                self._cursor = cursor + 1
                if t_pulse < self._last_trigger_t + frame_time:
                    self._ignored_triggers += 1  # arrived during exposure/readout
                    continue
                self._last_trigger_t = t_pulse
                t_start = t_pulse + self.trigger_latency_s
                deliver = (
                    t_start
                    + s.exposure_ms * 1e-3
                    + self._readout_s(s.roi)
                    + self.latency_s * random.uniform(0.5, 2.0)
                )
            self._sleep_until(deliver, max(deadline, deliver))
            with self._lock:
                return self._make_frame(t_start)

    def _make_frame(self, t_start: float) -> CameraFrame:
        """Render the frame whose exposure started at ``t_start`` (called under the lock)."""
        s = self._settings
        t_mid = t_start + 0.5 * s.exposure_ms * 1e-3
        z = self._kin.position_at(t_mid)  # as reported by the stage (also stored as truth)
        scale = self._bench.stage_scale
        v = self._kin.velocity_at(t_mid) * scale
        world = self._bench.world
        if s.gain_db:
            gain = 10 ** (s.gain_db / 20)
            world = dataclasses.replace(world, gray_per_ms=world.gray_per_ms * gain)
        image = render_fast(world, z * scale, s.roi, s.exposure_ms, v, self._rng)
        host_ns = time.perf_counter_ns()
        count = self._frame_count
        self._frame_count += 1
        self._complete += 1
        now = host_ns * 1e-9
        if self._first_t is None:
            self._first_t = now
        self._last_t = now
        self.truth.append((count, int(t_mid * 1e9), z))
        if self._limit_reached():
            self._running = False
        return CameraFrame(
            image=image,
            frame_count=count,
            cam_timestamp_ns=self.camera_clock_ns(t_start * 1e9),
            host_time_ns=host_ns,
            roi=s.roi,
            exposure_ms=s.exposure_ms,
        )

    def _limit_reached(self) -> bool:
        return self._frames_limit > 0 and self._complete >= self._frames_limit
