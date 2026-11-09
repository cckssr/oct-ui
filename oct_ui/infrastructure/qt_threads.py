"""Qt worker threads. The only module in infrastructure/ that imports PySide6.

* ``CameraWorker``: reads frames, emits them decimated for display and passes every frame
  to an optional consumer callback (acquisition) and an optional monitor callback (live
  helpers such as the fringe tracker, independent of the acquisition's consumer). With
  frame acknowledgement enabled at most one display frame is queued towards the GUI thread.
* ``StageWorker``: owns all stage I/O through a command queue, polls the status when idle and
  records fast ``StageSample`` streams during scans; ``position_at`` interpolates the recent
  polled positions for any host time. ``stop`` bypasses the queue and the polling loop.
* ``ConnectWorker``: opens devices off the GUI thread.
* ``ScanWorker``: runs a blocking job (scan, trigger test) of ``infrastructure.acquisition``
  against the two workers above, off the GUI thread.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Any

import numpy as np
from PySide6.QtCore import QThread, Signal

from oct_ui.core.models import (
    CAMERA_MAX_GRAY,
    CameraFrame,
    CameraSettings,
    StageSample,
    StageStatus,
)
from oct_ui.infrastructure.acquisition import ProgressFn, ScanError
from oct_ui.infrastructure.devices.base import CameraDevice, DeviceError, StageDevice
from oct_ui.infrastructure.logging import get_logger

_log = get_logger("threads")

# QThread defaults to a 512 KiB stack on macOS; importing/using pylablib (numba/llvmlite)
# overflows it and kills the process with SIGBUS. Python's own threads use 16 MiB there.
_THREAD_STACK_BYTES = 16 * 1024 * 1024


class _WorkerThread(QThread):
    """QThread with a stack large enough for the device libraries."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setStackSize(_THREAD_STACK_BYTES)


_RECENT_POSITIONS = 64
_MAX_POLL_FAILURES = 3  # consecutive failed stage status polls that end the worker
_ACK_TIMEOUT_S = 2.0


class _CommandQueue:
    """Thread-safe queue of callables executed on the worker thread, with Future results."""

    def __init__(self) -> None:
        self._q: queue.SimpleQueue[tuple[Callable[[], Any], Future]] = queue.SimpleQueue()

    def submit(self, fn: Callable[[], Any]) -> Future:
        future: Future = Future()
        self._q.put((fn, future))
        return future

    def run_pending(self) -> int:
        n = 0
        while True:
            try:
                fn, future = self._q.get_nowait()
            except queue.Empty:
                return n
            n += 1
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(fn())
            except Exception as exc:
                future.set_exception(exc)


class CameraWorker(_WorkerThread):
    """Camera read loop.

    Signals (delivered on the receiver's thread):
      frame_ready(CameraFrame): at most ``display_rate_hz`` frames per second
      stats_updated(dict): every ``1 / stats_rate_hz`` s, keys: fps, max_gray, saturated_pct,
          frames_missed, frames_dropped, frames_total (+ the device's stream_stats)
      settings_applied(CameraSettings, dict): after ``apply_settings`` finished; the dict has
          ``exposure_range_ms`` and ``max_fps`` for the new configuration
      settings_failed(str): ``apply_settings`` raised (streaming is restarted regardless)
      failed(str): fatal error, the loop has ended
    """

    frame_ready = Signal(object)
    stats_updated = Signal(object)
    settings_applied = Signal(object, object)
    settings_failed = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        camera: CameraDevice,
        display_rate_hz: float = 25.0,
        stats_rate_hz: float = 2.0,
        read_timeout_s: float = 0.2,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self._camera = camera
        self._display_period_s = 1.0 / display_rate_hz
        self._stats_period_s = 1.0 / stats_rate_hz
        self._read_timeout_s = read_timeout_s
        self._abort = threading.Event()
        self._commands = _CommandQueue()
        self._consumer: Callable[[CameraFrame], None] | None = None
        self._consumer_lock = threading.Lock()
        self._monitor: Callable[[CameraFrame], None] | None = None
        self._streaming = True
        self._ack_frames = False
        self._in_flight = 0
        self._in_flight_since = 0.0
        self._flight_lock = threading.Lock()

    # ---- thread-safe API ----------------------------------------------------------------
    def abort(self) -> None:
        self._abort.set()

    def enable_frame_ack(self, on: bool = True) -> None:
        """Back-pressure for ``frame_ready``: while a frame emitted earlier has not been
        acknowledged with :meth:`frame_handled`, no further frame is emitted (the camera thread
        keeps running; stale display frames are dropped instead of piling up in the GUI
        thread's event queue). A frame unacknowledged for ``_ACK_TIMEOUT_S`` is given up."""
        with self._flight_lock:
            self._ack_frames = on
            self._in_flight = 0

    def frame_handled(self) -> None:
        """Call (GUI thread) when a ``frame_ready`` frame has been processed."""
        with self._flight_lock:
            self._in_flight = max(0, self._in_flight - 1)

    @property
    def frames_in_flight(self) -> int:
        """``frame_ready`` frames emitted but not yet acknowledged (0 or 1 with ack enabled)."""
        return self._in_flight

    def _may_emit_frame(self, now: float) -> bool:
        with self._flight_lock:
            if not self._ack_frames:
                return True
            if self._in_flight and now - self._in_flight_since < _ACK_TIMEOUT_S:
                return False
            self._in_flight = 1
            self._in_flight_since = now
            return True

    def set_consumer(self, consumer: Callable[[CameraFrame], None] | None) -> None:
        """Every frame is passed to ``consumer`` on the worker thread (must not block)."""
        with self._consumer_lock:
            self._consumer = consumer

    def set_monitor(self, monitor: Callable[[CameraFrame], None] | None) -> None:
        """Like ``set_consumer`` but independent of it: scans do not replace the monitor.
        Called on the worker thread for every frame; must be cheap and must not block."""
        with self._consumer_lock:
            self._monitor = monitor

    def run_in_thread(self, fn: Callable[[CameraDevice], Any]) -> Future:
        """Run ``fn(camera)`` between two reads on the worker thread."""
        return self._commands.submit(lambda: fn(self._camera))

    def apply_settings(self, settings: CameraSettings) -> Future:
        """Stop streaming, apply, restart; emits ``settings_applied`` with the actual values."""

        def _apply() -> CameraSettings:
            self._camera.stop()
            try:
                actual = self._camera.apply(settings)
            except Exception as exc:
                self.settings_failed.emit(str(exc))
                raise
            finally:
                if self._streaming:
                    self._camera.start()
            limits = {
                "exposure_range_ms": self._camera.exposure_range_ms(),
                "max_fps": self._camera.max_frame_rate_fps(),
            }
            self.settings_applied.emit(actual, limits)
            return actual

        return self._commands.submit(_apply)

    def set_streaming(self, on: bool) -> Future:
        def _set() -> None:
            self._streaming = on
            if on:
                self._camera.start()
            else:
                self._camera.stop()

        return self._commands.submit(_set)

    # ---- thread body --------------------------------------------------------------------
    def run(self) -> None:
        cam = self._camera
        try:
            cam.start()
            last_emit = 0.0
            last_stats = time.perf_counter()
            window_frames = 0
            window_start = last_stats
            total = 0
            max_gray = 0
            saturated_pct = 0.0
            while not self._abort.is_set():
                self._commands.run_pending()
                frame = cam.read_frame(self._read_timeout_s)
                now = time.perf_counter()
                if frame is not None:
                    total += 1
                    window_frames += 1
                    with self._consumer_lock:
                        consumer, monitor = self._consumer, self._monitor
                    if consumer is not None:
                        consumer(frame)
                    if monitor is not None:
                        monitor(frame)
                    if now - last_emit >= self._display_period_s and self._may_emit_frame(now):
                        last_emit = now
                        img = frame.image
                        max_gray = int(img.max())
                        n_sat = np.count_nonzero(img >= CAMERA_MAX_GRAY)
                        saturated_pct = 100.0 * float(n_sat) / img.size
                        self.frame_ready.emit(frame)
                if now - last_stats >= self._stats_period_s:
                    stats = dict(cam.stream_stats)
                    stats.update(
                        fps=window_frames / max(now - window_start, 1e-9),
                        max_gray=max_gray,
                        saturated_pct=saturated_pct,
                        frames_total=total,
                        frames_missed=stats.get("frames_missed", 0)
                        + stats.get("frames_truncated", 0),
                        frames_dropped=stats.get("frames_dropped_by_consumer", 0),
                    )
                    self.stats_updated.emit(stats)
                    last_stats, window_start, window_frames = now, now, 0
        except Exception as exc:
            _log.error("camera worker failed: %s", exc, exc_info=not isinstance(exc, DeviceError))
            self.failed.emit(str(exc))
        finally:
            try:
                cam.stop()
            except Exception as exc:
                _log.warning("camera stop failed: %s", exc)


class StageWorker(_WorkerThread):
    """Owns the stage: serialises commands, polls the status, records fast position samples.

    Signals:
      status_updated(StageStatus): ``poll_idle_s`` when idle, ``poll_moving_s`` when moving
      command_failed(str): a command raised (message is the exception text)
      failed(str): the status poll itself failed (connection lost), the loop has ended
    """

    status_updated = Signal(object)
    command_failed = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        stage: StageDevice,
        poll_idle_s: float = 0.1,
        poll_moving_s: float = 0.05,
        parent: Any = None,
    ) -> None:
        super().__init__(parent)
        self._stage = stage
        self._poll_idle_s = poll_idle_s
        self._poll_moving_s = poll_moving_s
        self._abort = threading.Event()
        self._commands = _CommandQueue()
        # Motion commands run under ``_motion_lock``; ``stop`` takes it too and bumps the epoch,
        # so a motion command queued before a stop can never start the stage afterwards.
        self._motion_lock = threading.Lock()
        self._epoch = 0
        self._sampling = threading.Event()
        self._samples: deque[StageSample] = deque()
        self._last_status: StageStatus | None = None
        self._poll_failures = 0
        self._recent: deque[tuple[float, float, bool]] = deque(maxlen=_RECENT_POSITIONS)

    @property
    def last_status(self) -> StageStatus | None:
        return self._last_status

    def position_at(self, t_ns: float, max_age_s: float = 1.0) -> float | None:
        """Stage position at host time ``t_ns`` (``perf_counter_ns``): linear interpolation of
        the two nearest polled positions. After the newest poll the position is extrapolated
        while the stage was moving and held once it was at rest (at most ``max_age_s`` past the
        newest poll). ``None`` without recent data. Thread-safe."""
        try:
            pts = list(self._recent)
        except RuntimeError:  # mutated while copying
            return None
        if not pts:
            return None
        t = t_ns * 1e-9
        if t - pts[-1][0] > max_age_s:
            return None
        if len(pts) == 1 or (t > pts[-1][0] and not pts[-1][2]):
            return pts[-1][1]  # at rest after the newest poll: hold (no extrapolation)
        times = np.array([p[0] for p in pts])
        i = int(np.clip(np.searchsorted(times, t), 1, len(pts) - 1))
        (t0, p0, _), (t1, p1, _) = pts[i - 1], pts[i]
        if t1 <= t0:
            return p1
        return p0 + (p1 - p0) * (t - t0) / (t1 - t0)

    # ---- commands (thread-safe; executed in order on the worker thread) -----------------
    def abort(self) -> None:
        self._abort.set()

    def _submit(self, fn: Callable[[], Any], motion: bool = False) -> Future:
        epoch = self._epoch

        def _guarded() -> Any:
            try:
                if not motion:
                    return fn()
                with self._motion_lock:
                    if epoch != self._epoch:
                        _log.info("queued motion command dropped: a stop came first")
                        return None
                    return fn()
            except Exception as exc:
                self.command_failed.emit(str(exc))
                raise

        return self._commands.submit(_guarded)

    def home(self) -> Future:
        return self._submit(self._stage.home, motion=True)

    def move_to(self, position_um: float, velocity_um_s: float | None = None) -> Future:
        """Absolute move; with ``velocity_um_s`` the velocity is set right before it (one
        command, so a stop can never separate the two)."""

        def _move() -> None:
            if velocity_um_s is not None:
                self._stage.set_velocity(velocity_um_s)
            self._stage.move_to(position_um)

        return self._submit(_move, motion=True)

    def move_by(self, distance_um: float) -> Future:
        return self._submit(lambda: self._stage.move_by(distance_um), motion=True)

    def jog(self, direction: int) -> Future:
        return self._submit(lambda: self._stage.jog(direction), motion=True)

    def stop(self) -> Future:
        """Priority stop: runs in the calling thread right away, never behind queued commands
        or the status poll's sleep (it only waits for the single device call in progress).
        Motion commands queued before it are dropped; the returned future is already done."""
        future: Future = Future()
        try:
            with self._motion_lock:
                self._epoch += 1
                self._stage.stop()
        except Exception as exc:
            self.command_failed.emit(str(exc))
            future.set_exception(exc)
        else:
            future.set_result(None)
        return future

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> Future:
        return self._submit(lambda: self._stage.set_velocity(velocity_um_s, accel_um_s2))

    def run_in_thread(self, fn: Callable[[StageDevice], Any]) -> Future:
        return self._submit(lambda: fn(self._stage))

    def start_sampling(self) -> None:
        """Record fast ``StageSample`` reads (as fast as the device allows) into a buffer."""
        self._samples.clear()
        self._sampling.set()

    def stop_sampling(self) -> list[StageSample]:
        """Stop sampling and return everything recorded since ``start_sampling``."""
        self._sampling.clear()
        return self.take_samples()

    def take_samples(self) -> list[StageSample]:
        out: list[StageSample] = []
        while True:
            try:
                out.append(self._samples.popleft())
            except IndexError:
                return out

    # ---- thread body --------------------------------------------------------------------
    def _poll_status(self) -> StageStatus:
        t0 = time.perf_counter()
        status = self._stage.status()
        self._recent.append(
            (0.5 * (t0 + time.perf_counter()), status.position_um, status.is_moving)
        )
        self._last_status = status
        self.status_updated.emit(status)
        return status

    def _try_poll(self) -> StageStatus | None:
        """One status poll; a transient failure is skipped, ``_MAX_POLL_FAILURES`` in a row end
        the worker (connection lost)."""
        try:
            status = self._poll_status()
        except Exception as exc:
            self._poll_failures += 1
            if self._poll_failures >= _MAX_POLL_FAILURES:
                raise
            _log.warning("stage status poll failed (%d in a row): %s", self._poll_failures, exc)
            return None
        self._poll_failures = 0
        return status

    def run(self) -> None:
        last_status_t = 0.0
        moving = False
        try:
            while not self._abort.is_set():
                self._commands.run_pending()
                now = time.perf_counter()
                if self._sampling.is_set():
                    self._samples.append(self._stage.sample())
                    if now - last_status_t >= 0.1:
                        last_status_t = now
                        status = self._try_poll()
                        moving = status.is_moving if status is not None else moving
                    continue
                interval = self._poll_moving_s if moving else self._poll_idle_s
                if now - last_status_t >= interval:
                    last_status_t = now
                    status = self._try_poll()
                    if status is not None:
                        moving = status.is_moving or status.is_homing
                self._abort.wait(0.005)
        except Exception as exc:
            # a DeviceError already says what went wrong (e.g. unplugged); no traceback for it
            _log.error("stage worker failed: %s", exc, exc_info=not isinstance(exc, DeviceError))
            self.failed.emit(str(exc))


@dataclass
class ConnectResult:
    """``attempted`` names the devices the worker tried to open (``"camera"``, ``"stage"``)."""

    attempted: tuple[str, ...] = ()
    camera_error: str | None = None
    stage_error: str | None = None


class ConnectWorker(_WorkerThread):
    """Opens camera and/or stage (possibly slow USB/FTDI access) off the GUI thread.

    A device passed as None is skipped. Signals: finished_connecting(ConnectResult) with one
    error text per failed device.
    """

    finished_connecting = Signal(object)

    def __init__(
        self, camera: CameraDevice | None, stage: StageDevice | None, parent: Any = None
    ) -> None:
        super().__init__(parent)
        self._camera = camera
        self._stage = stage

    def run(self) -> None:
        result = ConnectResult()
        for name, device in (("camera", self._camera), ("stage", self._stage)):
            if device is None:
                continue
            result.attempted += (name,)
            try:
                device.open()
            except Exception as exc:
                _log.error("%s: cannot open: %s", name, exc)
                setattr(result, f"{name}_error", str(exc) or type(exc).__name__)
        self.finished_connecting.emit(result)


class ScanWorker(_WorkerThread):
    """Runs ``job(cancel_event, progress_fn)`` on its own thread.

    Signals:
      progress(float fraction, int frames, float position_um, str phase)
      job_finished(object): the job's return value (a ``Measurement`` or a trigger-test result)
      job_failed(str, str): message key of config.json "messages" and a detail text
    """

    progress = Signal(float, int, float, str)
    job_finished = Signal(object)
    job_failed = Signal(str, str)

    def __init__(
        self, job: Callable[[threading.Event, ProgressFn], Any], parent: Any = None
    ) -> None:
        super().__init__(parent)
        self._job = job
        self._cancel = threading.Event()

    def abort(self) -> None:
        """Request an abort; the job stops the stage and leaves a readable file."""
        self._cancel.set()

    @property
    def aborting(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> None:
        try:
            result = self._job(self._cancel, self.progress.emit)
        except ScanError as exc:
            _log.error("scan failed: %s", exc)
            self.job_failed.emit(exc.key, str(exc.fmt.get("detail", "")))
        except Exception as exc:
            _log.exception("scan job crashed")
            self.job_failed.emit("scan_failed", str(exc) or type(exc).__name__)
        else:
            self.job_finished.emit(result)
