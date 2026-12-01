"""Scan engine: executes a :class:`ScanPlan` on the camera and stage workers (CONCEPT 4, 5, 7).

The engine is Qt-free. It drives objects with the thread-safe worker API of
``CameraWorker`` / ``StageWorker`` (see :class:`CameraControl` / :class:`StageControl`) and
blocks its calling thread (the ``ScanWorker`` thread) until the scan is done::

    validate -> position (start - prerun, high speed) -> arm camera (+ KDC101 trigger)
    -> scan velocity, fast stage sampling, camera stream -> move to end + prerun
    -> collect frames (reduced on the camera thread, written on the writer thread)
    -> stop camera / sampling, restore live mode -> correlate -> process -> write -> result

Errors carry message keys of ``config.json`` ("messages"), never German text.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from oct_ui.core import correlation as corr
from oct_ui.core import pipeline
from oct_ui.core.fringe_search import (
    FringeFind,
    FringeSearchParams,
    FringeSearchPlan,
    FringeSearchResult,
    locate_fringe,
    plan_fringe_search,
)
from oct_ui.core.models import (
    CameraFrame,
    CameraInfo,
    CameraLimits,
    CameraSettings,
    CorrelationMethod,
    Measurement,
    ProcessingSettings,
    Roi,
    ScanDirection,
    ScanMode,
    ScanPlan,
    ScanSettings,
    StageSample,
    StageStatus,
    StripOrientation,
    TriggerSettings,
)
from oct_ui.core.processing import reduce_a_scan, reduce_b_scan
from oct_ui.core.scan_planning import (
    MIN_VELOCITY_UM_S,
    TRIGGER_MARGIN,
    TRIGGER_ROI_MARGIN,
    camera_roi_for_scan,
    frame_period_s,
)
from oct_ui.core.serialization import camera_info_to_dict, processing_to_dict
from oct_ui.infrastructure.logging import get_logger
from oct_ui.infrastructure.storage import (
    AsyncFrameWriter,
    FrameRow,
    MeasurementWriter,
    initial_attrs,
    measurement_attrs,
    new_measurement_path,
)

_log = get_logger("acquisition")

ProgressFn = Callable[[float, int, float, str], None]  # fraction, frames, position_um, phase
POSITION_TOLERANCE_UM = 1.0
_COMMAND_TIMEOUT_S = 15.0
_FRAME_SETTLE_S = 0.15
_FRAME_SETTLE_MAX_S = 1.5
_WARMUP_MIN_FRAMES = 8
_WARMUP_MIN_S = 0.05
_RATE_PROBE_S = 0.1  # frame-rate measurement before a fringe-search sweep


class ScanError(Exception):
    """A scan or test could not be run; ``key`` is a message key of config.json."""

    def __init__(self, key: str, **fmt: Any) -> None:
        super().__init__(key + (f" {fmt}" if fmt else ""))
        self.key = key
        self.fmt = fmt


class _Abort(Exception):
    """Internal: the user aborted."""


class CameraControl(Protocol):
    """What the engine needs from ``CameraWorker``."""

    def apply_settings(self, settings: CameraSettings) -> Future: ...

    def set_streaming(self, on: bool) -> Future: ...

    def set_consumer(self, consumer: Callable[[CameraFrame], None] | None) -> None: ...

    def run_in_thread(self, fn: Callable[[Any], Any]) -> Future: ...


class StageControl(Protocol):
    """What the engine needs from ``StageWorker``."""

    @property
    def last_status(self) -> StageStatus | None: ...

    def move_to(self, position_um: float) -> Future: ...

    def set_velocity(self, velocity_um_s: float, accel_um_s2: float | None = None) -> Future: ...

    def stop(self) -> Future: ...

    def run_in_thread(self, fn: Callable[[Any], Any]) -> Future: ...

    def start_sampling(self) -> None: ...

    def stop_sampling(self) -> list[StageSample]: ...

    def take_samples(self) -> list[StageSample]: ...


@dataclass(frozen=True)
class EngineConfig:
    positioning_velocity_um_s: float = 2000.0
    app_version: str = ""
    writer_queue: int = 4096
    flush_interval_s: float = 1.0
    timeout_margin_s: float = 15.0  # added to the planned duration before a scan times out
    sync_offset_ns: float = 0.0  # calibration (CONCEPT 4.4), applied to the timestamp method
    length_scale: float = 1.0  # calibration (CONCEPT 4.4), applied to all positions
    calibrations: dict[str, Any] = field(default_factory=dict)
    devices: dict[str, Any] = field(default_factory=dict)  # serial numbers etc. for the file
    lateral_um_per_px: float | None = None


@dataclass(frozen=True)
class TriggerTestResult:
    expected: int
    received: int
    step_nm: float
    velocity_um_s: float

    @property
    def missed(self) -> int:
        return max(0, self.expected - self.received)

    @property
    def ok(self) -> bool:
        return self.received == self.expected


@dataclass(frozen=True)
class _DeviceState:
    camera_settings: CameraSettings
    camera_info: CameraInfo
    stage_status: StageStatus


def _result(future: Future, timeout_s: float = _COMMAND_TIMEOUT_S) -> Any:
    try:
        return future.result(timeout_s)
    except FutureTimeout as exc:
        raise ScanError("scan_device_timeout") from exc


class _Collector:
    """Camera-thread consumer: reduces every frame to its signal and hands rows to the writer."""

    def __init__(
        self,
        settings: ScanSettings,
        signal_names: Iterable[str],
        writer: AsyncFrameWriter | None,
        save_raw: bool,
        region: Roi | None = None,
    ):
        self._s = settings
        self._region = region
        self._writer = writer
        self._save_raw = save_raw
        self.expected_roi: Roi | None = None
        self.roi: Roi | None = None
        self.frame_count: list[int] = []
        self.cam_timestamp_ns: list[float] = []
        self.host_time_ns: list[int] = []
        self.signals: dict[str, list[np.ndarray | float]] = {n: [] for n in signal_names}
        self.last_host_ns = 0

    @property
    def count(self) -> int:
        return len(self.host_time_ns)

    def _region_image(self, frame: CameraFrame) -> np.ndarray:
        """The part of the frame inside the marked region (the camera ROI may be larger because
        of its snapping)."""
        region, roi = self._region, frame.roi
        assert region is not None
        x0, x1 = max(region.x0, roi.x0), min(region.x1, roi.x1)
        y0, y1 = max(region.y0, roi.y0), min(region.y1, roi.y1)
        return frame.image[y0 - roi.y0 : y1 - roi.y0 + 1, x0 - roi.x0 : x1 - roi.x0 + 1]

    def _reduce_a_scan(self, frame: CameraFrame) -> dict[str, np.ndarray | float]:
        s, roi = self._s, frame.roi
        if self._region is not None:
            sub = self._region_image(frame)
            px, py = s.pixel if s.pixel is not None else (None, None)
            if px is None or py is None or not self._region.contains(px, py):
                px, py = (
                    (self._region.x0 + self._region.x1) // 2,
                    (self._region.y0 + self._region.y1) // 2,
                )
            return {
                "pixel": float(frame.image[py - roi.y0, px - roi.x0]),
                "region_mean": float(sub.mean(dtype=np.float64)),
            }
        assert s.pixel is not None
        pix = (s.pixel[0] - roi.x0, s.pixel[1] - roi.y0)
        stack = frame.image[None]
        return {
            "pixel": float(reduce_a_scan(stack, pix, region=1)[0]),
            "region_mean": float(reduce_a_scan(stack, pix, region=max(1, s.a_scan_region_px))[0]),
        }

    def _reduce_b_scan(self, frame: CameraFrame) -> dict[str, np.ndarray | float]:
        s, roi = self._s, frame.roi
        if self._region is not None:
            sub = self._region_image(frame)
            return {"lines": reduce_b_scan(sub[None], s.strip_orientation)[0]}
        assert s.strip_center is not None
        lo = s.strip_center - s.strip_width // 2
        hi = lo + s.strip_width
        if s.strip_orientation is StripOrientation.HORIZONTAL:
            sub = frame.image[max(lo, roi.y0) - roi.y0 : min(hi, roi.y1 + 1) - roi.y0]
        else:
            sub = frame.image[:, max(lo, roi.x0) - roi.x0 : min(hi, roi.x1 + 1) - roi.x0]
        return {"lines": reduce_b_scan(sub[None], s.strip_orientation)[0]}

    def __call__(self, frame: CameraFrame) -> None:
        if self.expected_roi is not None and frame.roi != self.expected_roi:
            return  # stale frame from before the scan configuration was applied
        if self.roi is None:
            self.roi = frame.roi
        signals = (
            self._reduce_a_scan(frame)
            if self._s.mode is ScanMode.A_SCAN
            else self._reduce_b_scan(frame)
        )
        index = self.count
        count = -1 if frame.frame_count is None else int(frame.frame_count)
        ts = float("nan") if frame.cam_timestamp_ns is None else float(frame.cam_timestamp_ns)
        for name, value in signals.items():
            self.signals[name].append(value)
        self.frame_count.append(count)
        self.cam_timestamp_ns.append(ts)
        self.host_time_ns.append(int(frame.host_time_ns))
        self.last_host_ns = frame.host_time_ns
        if self._writer is not None:
            raw = frame.image if self._save_raw else None
            self._writer.put(FrameRow(index, count, ts, int(frame.host_time_ns), signals, raw))

    def arrays(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray]]:
        return (
            np.asarray(self.frame_count, dtype=np.int64),
            np.asarray(self.cam_timestamp_ns, dtype=np.float64),
            np.asarray(self.host_time_ns, dtype=np.int64),
            {name: np.asarray(v, dtype=np.float64) for name, v in self.signals.items()},
        )


def _b_scan_line_length(plan: ScanPlan, roi: Roi) -> int:
    """Samples per B-scan line the collector produces when the camera delivers ``roi``."""
    horizontal = plan.settings.strip_orientation is StripOrientation.HORIZONTAL
    region = plan.region
    if region is None:
        return roi.width if horizontal else roi.height
    if horizontal:
        return min(region.x1, roi.x1) - max(region.x0, roi.x0) + 1
    return min(region.y1, roi.y1) - max(region.y0, roi.y0) + 1


def _signal_tails(plan: ScanPlan) -> dict[str, tuple[int, ...]]:
    s, roi = plan.settings, plan.camera_roi
    if s.mode is ScanMode.A_SCAN:
        return {"pixel": (), "region_mean": ()}
    extent = plan.region or roi
    n = extent.width if s.strip_orientation is StripOrientation.HORIZONTAL else extent.height
    return {"lines": (n,)}


def _stage_arrays(samples: list[StageSample]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (
        np.array([x.t_request_ns for x in samples], dtype=np.int64),
        np.array([x.t_reply_ns for x in samples], dtype=np.int64),
        np.array([x.position_um for x in samples], dtype=np.float64),
    )


class ScanEngine:
    """Runs scans and trigger tests. One instance per run; blocking, call from a worker thread."""

    def __init__(
        self, camera: CameraControl, stage: StageControl, config: EngineConfig | None = None
    ) -> None:
        self._camera = camera
        self._stage = stage
        self._cfg = config or EngineConfig()

    # ---- device helpers ------------------------------------------------------------------
    def _query_state(self) -> _DeviceState:
        try:
            cam_state = _result(
                self._camera.run_in_thread(lambda c: (c.is_open, c.info, c.settings))
            )
            status = _result(self._stage.run_in_thread(lambda st: st.status()))
        except ScanError:
            raise
        except Exception as exc:
            raise ScanError("scan_not_connected") from exc
        is_open, info, settings = cam_state
        if not is_open:
            raise ScanError("scan_not_connected")
        if not status.is_homed or status.is_homing:
            raise ScanError("scan_not_homed")
        return _DeviceState(settings, info, status)

    def _wait_stage_at(
        self,
        target_um: float,
        cancel: threading.Event,
        timeout_s: float,
        tick: Callable[[], float | None] | None = None,
        tolerance_um: float = POSITION_TOLERANCE_UM,
    ) -> None:
        """Block until the stage reached ``target_um``.

        With ``tick`` (called every ~10 ms) the position comes from the fast sample stream,
        otherwise from the polled status (which must be not moving).
        """
        t_command = time.perf_counter()
        deadline = t_command + timeout_s
        while True:
            if cancel.is_set():
                raise _Abort
            if tick is not None:
                pos, moving = tick(), False
            else:
                status = self._stage.last_status
                settled = time.perf_counter() - t_command > 0.05  # status must be post-command
                pos = status.position_um if status is not None and settled else None
                moving = status.is_moving if status is not None else False
            if pos is not None and abs(pos - target_um) <= tolerance_um and not moving:
                return
            if time.perf_counter() > deadline:
                last = self._stage.last_status
                _log.warning(
                    "stage timeout after %.1f s: target %.1f um, last position %s, moving=%s, "
                    "velocity %s, %s",
                    timeout_s,
                    target_um,
                    f"{last.position_um:.1f} um" if last is not None else "unknown",
                    last.is_moving if last is not None else "unknown",
                    f"{last.velocity_um_s:.1f} um/s" if last is not None else "unknown",
                    "position from the sample stream" if tick is not None else "polled status",
                )
                raise ScanError("scan_stage_timeout")
            time.sleep(0.01)

    def _position(self, z_um: float, velocity_um_s: float, cancel: threading.Event) -> None:
        """Move to ``z_um`` at ``velocity_um_s`` and wait."""
        _result(self._stage.set_velocity(velocity_um_s))
        _result(self._stage.move_to(z_um))
        current = self._stage.last_status
        distance = abs(z_um - current.position_um) if current else 25_000.0
        _log.debug(
            "position to %.1f um at %.0f um/s (%.1f um away, stage reports %s)",
            z_um,
            velocity_um_s,
            distance,
            f"{current.velocity_um_s:.0f} um/s" if current else "no status",
        )
        self._wait_stage_at(
            z_um, cancel, distance / max(velocity_um_s, 1.0) + self._cfg.timeout_margin_s
        )

    def _warm_up(self, collector: _Collector, fps: float, cancel: threading.Event) -> None:
        """Let the free-running camera deliver a few frames before the stage starts moving, so
        start-up hiccups of the stream do not coincide with the scan."""
        target = max(_WARMUP_MIN_FRAMES, int(_WARMUP_MIN_S * fps))
        deadline = time.perf_counter() + 3.0 + target / fps
        while collector.count < target and time.perf_counter() < deadline:
            if cancel.is_set():
                raise _Abort
            time.sleep(0.005)

    def _wait_frames_settled(
        self, collector: _Collector, expected: int | None, cancel: threading.Event
    ) -> None:
        """Triggered mode: let the last frames arrive (count reached or no new frame)."""
        t_start = last_change = time.perf_counter()
        last = collector.count
        while time.perf_counter() - t_start < _FRAME_SETTLE_MAX_S:
            if cancel.is_set():
                raise _Abort
            if expected is not None and collector.count >= expected:
                return
            if collector.count != last:
                last, last_change = collector.count, time.perf_counter()
            elif time.perf_counter() - last_change > _FRAME_SETTLE_S:
                return
            time.sleep(0.01)

    # ---- the scan ------------------------------------------------------------------------
    def run(
        self,
        plan: ScanPlan,
        processing: ProcessingSettings,
        data_dir: Path,
        cancel: threading.Event | None = None,
        progress: ProgressFn | None = None,
    ) -> Measurement:
        """Execute ``plan`` and return the processed measurement (also saved to ``data_dir``).

        An abort returns a measurement with ``aborted=True`` and no processed data; any other
        failure raises :class:`ScanError` (the partial file stays on disk).
        """
        cancel = cancel or threading.Event()
        report = progress or (lambda *_: None)
        if not plan.ok or plan.settings.mode is ScanMode.VOLUME:  # volume scans: phase P6
            raise ScanError("scan_invalid_plan")
        s, cfg = plan.settings, self._cfg
        state = self._query_state()
        hw = s.method is CorrelationMethod.HW_TRIGGER
        if hw and not state.camera_info.supports_hw_trigger:
            raise ScanError("scan_no_hw_trigger")

        forward = s.direction is ScanDirection.FORWARD
        prerun = max(s.prerun_um, 0.0)
        z_from = s.sweep_start_um - prerun if forward else s.sweep_start_um + prerun
        z_to = s.sweep_end_um + prerun if forward else s.sweep_end_um - prerun
        scan_settings = dataclasses.replace(
            state.camera_settings,
            exposure_ms=s.exposure_ms,
            roi=plan.camera_roi,
            frame_rate_fps=None if hw else plan.frame_rate_fps,
            hw_trigger=hw,
        )
        restore = dataclasses.replace(state.camera_settings, hw_trigger=False)

        path = new_measurement_path(data_dir, s.mode.value, s.method.value)
        tails = _signal_tails(plan)
        attrs0 = initial_attrs(
            s,
            plan,
            app_version=cfg.app_version,
            camera_info=camera_info_to_dict(state.camera_info),
            camera_settings=dataclasses.asdict(scan_settings),
            devices=cfg.devices,
            calibrations=cfg.calibrations,
            roi=list(dataclasses.astuple(plan.camera_roi)),
        )
        attrs0["lateral_um_per_px"] = cfg.lateral_um_per_px
        attrs0["sync_offset_ns"] = cfg.sync_offset_ns
        attrs0["length_scale"] = cfg.length_scale
        writer = MeasurementWriter(
            path,
            attrs0,
            signal_tails=tails,
            raw_shape=plan.camera_roi.shape if s.save_raw else None,
            flush_interval_s=cfg.flush_interval_s,
        )
        awriter = AsyncFrameWriter(writer, max_queue=cfg.writer_queue)
        awriter.start()
        collector = _Collector(s, tails, awriter, s.save_raw, region=plan.region)
        samples: list[StageSample] = []
        camera_stats: dict[str, Any] = {}
        failure: Exception | None = None
        aborted = False
        trigger_armed = False
        sampling = False

        def drain_samples() -> float | None:
            new = self._stage.take_samples()
            if new:
                samples.extend(new)
                writer.append_stage(*_stage_arrays(new))
            return samples[-1].position_um if samples else None

        try:
            report(0.0, 0, state.stage_status.position_um, "positioning")
            self._position(z_from, cfg.positioning_velocity_um_s, cancel)

            _result(self._camera.set_streaming(False))
            actual = _result(self._camera.apply_settings(scan_settings))
            collector.expected_roi = actual.roi
            if s.mode is ScanMode.B_SCAN:
                expected_n, got_n = tails["lines"][0], _b_scan_line_length(plan, actual.roi)
                if got_n != expected_n:  # the camera quantised the ROI differently than planned
                    detail = f"planned {plan.camera_roi}, camera {actual.roi}"
                    raise ScanError("scan_roi_mismatch", detail=detail)
            if hw:
                assert plan.trigger is not None
                trigger = plan.trigger
                _result(self._stage.run_in_thread(lambda st: st.configure_trigger(trigger)))
                trigger_armed = True
            _result(self._stage.set_velocity(plan.velocity_um_s))

            self._stage.start_sampling()
            sampling = True
            self._camera.set_consumer(collector)
            _result(self._camera.set_streaming(True))
            if not hw:
                self._warm_up(collector, plan.frame_rate_fps, cancel)
            t_start = time.perf_counter()
            _result(self._stage.move_to(z_to))

            span = max(abs(z_to - z_from), 1e-9)
            last_report = 0.0

            def tick() -> float | None:
                nonlocal last_report
                pos = drain_samples()
                now = time.perf_counter()
                if now - last_report > 0.1:
                    last_report = now
                    frac = 0.0 if pos is None else min(max(abs(pos - z_from) / span, 0.0), 1.0)
                    report(frac, collector.count, pos if pos is not None else z_from, "scanning")
                return pos

            self._wait_stage_at(
                z_to,
                cancel,
                plan.duration_s * 1.5 + cfg.timeout_margin_s,
                tick=tick,
                tolerance_um=min(POSITION_TOLERANCE_UM, 0.25 * span),
            )
            if hw:
                self._wait_frames_settled(collector, plan.n_frames, cancel)
            else:
                time.sleep(2.0 / plan.frame_rate_fps + 0.01)  # frames still in flight
            _log.info(
                "scan motion done after %.2f s, %d frames",
                time.perf_counter() - t_start,
                collector.count,
            )
        except _Abort:
            aborted = True
        except Exception as exc:
            failure = exc
        finally:
            camera_stats = self._cleanup(
                cancel_motion=aborted or failure is not None,
                restore=restore,
                restore_velocity=state.stage_status.velocity_um_s,
                disable_trigger=trigger_armed,
            )
            tail = self._stage.stop_sampling() if sampling else []
            if tail:
                samples.extend(tail)
                writer.append_stage(*_stage_arrays(tail))
            awriter.close()

        report(1.0, collector.count, z_to, "processing")
        try:
            return self._finish(
                plan,
                processing,
                writer,
                awriter,
                collector,
                samples,
                camera_stats,
                path,
                attrs0,
                aborted,
                failure,
            )
        finally:
            writer.close()

    def _cleanup(
        self,
        *,
        cancel_motion: bool,
        restore: CameraSettings,
        restore_velocity: float,
        disable_trigger: bool,
    ) -> dict[str, Any]:
        """Stop camera, stage motion and trigger; restore live mode. Never raises."""
        stats: dict[str, Any] = {}

        def attempt(label: str, fn: Callable[[], Any]) -> Any:
            try:
                return fn()
            except Exception as exc:
                _log.warning("scan cleanup (%s) failed: %s", label, exc)
                return None

        attempt("consumer", lambda: self._camera.set_consumer(None))
        attempt("stop camera", lambda: _result(self._camera.set_streaming(False)))
        got = attempt(
            "camera stats",
            lambda: _result(self._camera.run_in_thread(lambda c: dict(c.stream_stats))),
        )
        if got:
            stats = got
        if cancel_motion:
            attempt("stop stage", lambda: _result(self._stage.stop()))
        if disable_trigger:
            attempt(
                "disable trigger",
                lambda: _result(self._stage.run_in_thread(lambda st: st.configure_trigger(None))),
            )
        attempt("restore velocity", lambda: _result(self._stage.set_velocity(restore_velocity)))
        attempt("restore camera", lambda: _result(self._camera.apply_settings(restore)))
        attempt("live mode", lambda: _result(self._camera.set_streaming(True)))
        return stats

    def _finish(
        self,
        plan: ScanPlan,
        processing: ProcessingSettings,
        writer: MeasurementWriter,
        awriter: AsyncFrameWriter,
        collector: _Collector,
        samples: list[StageSample],
        camera_stats: dict[str, Any],
        path: Path,
        attrs0: dict[str, Any],
        aborted: bool,
        failure: Exception | None,
    ) -> Measurement:
        s, cfg = plan.settings, self._cfg
        counts, cam_ts, host, signals = collector.arrays()
        req, rep, pos = _stage_arrays(samples)
        if awriter.rows_written != collector.count or awriter.overruns:
            writer.write_frame_arrays(counts, cam_ts, host, signals)
        attrs: dict[str, Any] = {
            "aborted": aborted or failure is not None,
            "camera_stats": {
                k: v for k, v in camera_stats.items() if isinstance(v, int | float | type(None))
            },
            "writer_overruns": awriter.overruns,
            "writer_error": awriter.error,
            "error": None if failure is None else str(failure),
            "roi": list(dataclasses.astuple(collector.roi)) if collector.roi else None,
        }
        m = Measurement(
            settings=s,
            plan=plan,
            frame_count=counts,
            cam_timestamp_ns=cam_ts,
            host_time_ns=host,
            signals=signals,
            stage_poll_request_ns=req,
            stage_poll_reply_ns=rep,
            stage_poll_position_um=pos,
            processing=processing,
            attrs={**attrs0, **{k: v for k, v in attrs.items() if v is not None}},
            path=str(path),
            aborted=aborted or failure is not None,
        )
        writer.update_attrs(attrs)
        if failure is not None:
            if isinstance(failure, ScanError):
                raise failure
            raise ScanError("scan_failed", detail=str(failure) or type(failure).__name__)
        if aborted:
            return m
        if collector.count == 0:
            writer.update_attrs({"aborted": True, "error": "no frames"})
            raise ScanError("scan_no_frames")
        try:
            m = pipeline.evaluate(
                m,
                s.method,
                processing,
                sync_offset_ns=cfg.sync_offset_ns,
                length_scale=cfg.length_scale,
            )
        except ValueError as exc:
            writer.update_attrs({"aborted": True, "error": str(exc)})
            raise ScanError("scan_failed", detail=str(exc)) from exc
        assert m.quality is not None and m.z_um is not None
        notes = list(m.quality.notes)
        if awriter.overruns:
            notes.append(f"writer_overruns:{awriter.overruns}")
        for key in ("frames_dropped_by_consumer", "frames_missed", "triggers_ignored"):
            if camera_stats.get(key):
                notes.append(f"camera_{key}:{camera_stats[key]}")
        m = dataclasses.replace(m, quality=dataclasses.replace(m.quality, notes=tuple(notes)))
        writer.write_axis(m.z_um, m.valid, m.placed)  # type: ignore[arg-type]
        writer.write_processed(
            m.processed,
            {"processing": processing_to_dict(processing), "method_used": s.method.value},
        )
        writer.update_attrs(measurement_attrs(m))
        if awriter.error:
            raise ScanError("scan_write_failed", detail=awriter.error)
        return m

    # ---- trigger test (P4) ---------------------------------------------------------------
    def trigger_test(
        self,
        cancel: threading.Event | None = None,
        progress: ProgressFn | None = None,
        *,
        n_pulses: int = 50,
        step_counts: int = 3,
        exposure_ms: float = 0.2,
        lead_um: float = 3.0,
    ) -> TriggerTestResult:
        """Move over ``n_pulses * step`` and count the frames the camera delivers for the
        KDC101 pulses. Verifies the trigger cable (CONCEPT 4.2)."""
        cancel = cancel or threading.Event()
        report = progress or (lambda *_: None)
        state = self._query_state()
        if not state.camera_info.supports_hw_trigger:
            raise ScanError("scan_no_hw_trigger")
        limits = CameraLimits.from_info(state.camera_info)
        roi = Roi(0, 0, limits.roi_width_multiple - 1, 15)
        step_um = step_counts * 1e-3 * (1e6 / 34_304)
        period_s = frame_period_s(exposure_ms, roi, limits, TRIGGER_MARGIN, TRIGGER_ROI_MARGIN)
        velocity = step_um / period_s
        pos0 = state.stage_status.position_um
        length = n_pulses * step_um + 2 * lead_um
        forward = pos0 + length <= state.stage_status.max_um
        sign = 1.0 if forward else -1.0
        trigger = TriggerSettings(
            start_um=pos0 + sign * lead_um,
            step_counts=step_counts,
            num_pulses=n_pulses,
            forward=forward,
        )
        z_to = pos0 + sign * length
        test_settings = dataclasses.replace(
            state.camera_settings,
            exposure_ms=exposure_ms,
            roi=roi,
            frame_rate_fps=None,
            hw_trigger=True,
        )
        restore = dataclasses.replace(state.camera_settings, hw_trigger=False)
        received = 0
        lock = threading.Lock()
        expected_roi: list[Roi] = []

        def consumer(frame: CameraFrame) -> None:
            nonlocal received
            if expected_roi and frame.roi == expected_roi[0]:
                with lock:
                    received += 1

        armed = False
        try:
            _result(self._camera.set_streaming(False))
            actual = _result(self._camera.apply_settings(test_settings))
            expected_roi.append(actual.roi)
            _result(self._stage.run_in_thread(lambda st: st.configure_trigger(trigger)))
            armed = True
            _result(self._stage.set_velocity(velocity))
            self._camera.set_consumer(consumer)
            _result(self._camera.set_streaming(True))
            _result(self._stage.move_to(z_to))
            self._wait_stage_at(z_to, cancel, length / velocity + self._cfg.timeout_margin_s)
            deadline = time.perf_counter() + _FRAME_SETTLE_MAX_S
            last, last_change = received, time.perf_counter()
            while time.perf_counter() < deadline and received < n_pulses:
                if received != last:
                    last, last_change = received, time.perf_counter()
                elif time.perf_counter() - last_change > _FRAME_SETTLE_S:
                    break
                time.sleep(0.01)
        except _Abort:
            raise ScanError("scan_aborted") from None
        finally:
            self._cleanup(
                cancel_motion=True,
                restore=restore,
                restore_velocity=state.stage_status.velocity_um_s,
                disable_trigger=armed,
            )
        report(1.0, received, z_to, "done")
        return TriggerTestResult(n_pulses, received, step_counts * 1e6 / 34_304, velocity)

    # ---- fringe search (P5) --------------------------------------------------------------
    def _sweep(
        self,
        z_from: float,
        z_to: float,
        velocity_um_s: float,
        plan: FringeSearchPlan,
        settings: ScanSettings,
        roi: Roi,
        cancel: threading.Event,
        report: Callable[[float, str], None],
    ) -> tuple[np.ndarray, np.ndarray]:
        """Move from ``z_from`` to ``z_to`` at ``velocity_um_s`` with the camera running in the
        search configuration; returns ``(z_um, region_mean)`` of the frames inside the move
        (timestamp correlation with the stage sample stream)."""
        collector = _Collector(settings, ("pixel", "region_mean"), None, False)
        collector.expected_roi = roi
        samples: list[StageSample] = []
        self._position(z_from, self._cfg.positioning_velocity_um_s, cancel)
        self._stage.start_sampling()
        self._camera.set_consumer(collector)
        try:
            self._warm_up(collector, plan.fps, cancel)
            # the camera may deliver fewer frames than planned (busy host): keep the planned
            # displacement per frame by scaling the velocity with the measured frame rate
            n0, t0 = collector.count, time.perf_counter()
            if cancel.wait(_RATE_PROBE_S):
                raise _Abort
            fps_measured = (collector.count - n0) / (time.perf_counter() - t0)
            # (never below a tenth of the planned velocity: a starved camera must not stall the
            # search for minutes, it rather finds nothing)
            velocity_um_s = max(
                min(velocity_um_s, velocity_um_s / plan.fps * fps_measured),
                0.1 * velocity_um_s,
                MIN_VELOCITY_UM_S,
            )
            _log.info("fringe sweep: %.0f fps measured, %.1f um/s", fps_measured, velocity_um_s)
            _result(self._stage.set_velocity(velocity_um_s))
            _result(self._stage.move_to(z_to))
            span = max(abs(z_to - z_from), 1e-9)
            tolerance = min(POSITION_TOLERANCE_UM, 0.25 * span)

            def tick() -> float | None:
                samples.extend(self._stage.take_samples())
                pos = samples[-1].position_um if samples else None
                if pos is not None:
                    report(min(max(abs(pos - z_from) / span, 0.0), 1.0), "")
                return pos

            self._wait_stage_at(
                z_to,
                cancel,
                span / max(velocity_um_s, 1.0) * 1.5 + self._cfg.timeout_margin_s,
                tick=tick,
                tolerance_um=tolerance,
            )
            time.sleep(2.0 / plan.fps + 0.01)
            # the sample stream says "arrived" up to a few ms before the controller reports the
            # move as finished: wait for the polled status (the sampling loop keeps updating
            # it) so the next velocity/move command never hits a stage that is still moving
            self._wait_stage_at(z_to, cancel, self._cfg.timeout_margin_s, tolerance_um=tolerance)
        finally:
            self._camera.set_consumer(None)
            samples.extend(self._stage.stop_sampling())
        counts, cam_ts, host, signals = collector.arrays()
        if len(host) < 8 or len(samples) < 2:
            raise ScanError("scan_no_frames")
        req, rep, pos = _stage_arrays(samples)
        _log.info(
            "fringe sweep %.1f -> %.1f um at %.0f um/s (%.0f of %.0f fps): %d frames, %d samples",
            z_from,
            z_to,
            velocity_um_s,
            fps_measured,
            plan.fps,
            len(host),
            len(samples),
        )
        stage_t = 0.5 * (req.astype(np.float64) + rep.astype(np.float64))
        near = (stage_t >= host.min() - pipeline.STAGE_SPAN_MARGIN_NS) & (
            stage_t <= host.max() + pipeline.STAGE_SPAN_MARGIN_NS
        )
        assignment = corr.assign_timestamp(
            counts if (counts >= 0).any() else None,
            cam_ts if np.isfinite(cam_ts).any() else None,
            host,
            stage_t[near],
            pos[near],
            plan.exposure_ms,
            sync_offset_ns=self._cfg.sync_offset_ns,
        )
        ok = assignment.valid & (assignment.z_um >= min(z_from, z_to) - 1.0)
        ok &= assignment.z_um <= max(z_from, z_to) + 1.0
        return assignment.z_um[ok], signals["region_mean"][ok]

    def fringe_search(
        self,
        pixel: tuple[int, int],
        range_um: float,
        cancel: threading.Event | None = None,
        progress: ProgressFn | None = None,
        params: FringeSearchParams | None = None,
        region_px: int = 5,
        roi_size: int = 16,
    ) -> FringeSearchResult:
        """Automatic white-light fringe search around the current stage position.

        Coarse pass: sweep ``position +/- range_um`` at a velocity where fringes are still
        resolved (small ROI, high fps, contrast factor above ``min_contrast``), tracking the
        modulation of the picked-pixel region against the stage position. Fine pass: sweep
        ``+/- fine_half_range_um`` around the coarse maximum at a fraction of a fringe per
        frame. The stage ends at the position of maximum modulation (back at the start if
        nothing was found). Abort leaves the stage stopped (``aborted=True``).
        """
        cancel = cancel or threading.Event()
        report = progress or (lambda *_: None)
        p = params or FringeSearchParams()
        state = self._query_state()
        status = state.stage_status
        limits = CameraLimits.from_info(state.camera_info)
        start_um = status.position_um
        lo = max(start_um - range_um, status.min_um)
        hi = min(start_um + range_um, status.max_um)
        settings = ScanSettings(
            ScanMode.A_SCAN,
            CorrelationMethod.TIMESTAMP,
            lo,
            hi,
            p.step_um * 1e3,
            state.camera_settings.exposure_ms,
            pixel=pixel,
            a_scan_roi_size=roi_size,
            a_scan_region_px=region_px,
        )
        roi, errors = camera_roi_for_scan(settings, limits)
        if errors or hi <= lo:
            raise ScanError("scan_invalid_plan")
        plan = plan_fringe_search(limits, roi.height, state.camera_settings.exposure_ms, p)
        search_settings = dataclasses.replace(
            state.camera_settings,
            exposure_ms=plan.exposure_ms,
            roi=roi,
            frame_rate_fps=plan.fps,
            hw_trigger=False,
        )
        restore = dataclasses.replace(state.camera_settings, hw_trigger=False)
        coarse: FringeFind | None = None
        fine: FringeFind | None = None
        aborted = failed = False
        try:
            report(0.0, 0, start_um, "positioning")
            _result(self._camera.set_streaming(False))
            actual = _result(self._camera.apply_settings(search_settings))
            search_roi = actual.roi
            _result(self._camera.set_streaming(True))

            def phase_report(phase: str, lo_f: float, hi_f: float):
                return lambda frac, _text: report(lo_f + (hi_f - lo_f) * frac, 0, start_um, phase)

            z, y = self._sweep(
                lo,
                hi,
                plan.velocity_um_s,
                plan,
                settings,
                search_roi,
                cancel,
                phase_report("search_coarse", 0.05, 0.7),
            )
            coarse = locate_fringe(z, y, p.coarse_window_um, p.min_snr)
            best = start_um
            if coarse.found:
                best = coarse.position_um
                f_lo = max(best - plan.fine_half_range_um, status.min_um)
                f_hi = min(best + plan.fine_half_range_um, status.max_um)
                z, y = self._sweep(
                    f_lo,
                    f_hi,
                    plan.fine_velocity_um_s,
                    plan,
                    settings,
                    search_roi,
                    cancel,
                    phase_report("search_fine", 0.7, 0.95),
                )
                fine = locate_fringe(z, y, p.fine_window_um, p.min_snr)
                if fine.found:
                    best = fine.position_um
            report(0.95, 0, best, "returning")
            self._position(best, self._cfg.positioning_velocity_um_s, cancel)
        except _Abort:
            aborted = True
        except Exception:
            failed = True
            raise
        finally:
            self._cleanup(
                cancel_motion=aborted or failed,
                restore=restore,
                restore_velocity=status.velocity_um_s,
                disable_trigger=False,
            )
        report(1.0, 0, start_um, "done")
        found = bool(coarse is not None and coarse.found)
        position = (
            fine.position_um
            if fine is not None and fine.found
            else coarse.position_um
            if found and coarse is not None
            else float("nan")
        )
        return FringeSearchResult(
            found=found and not aborted,
            position_um=position if not aborted else float("nan"),
            start_um=start_um,
            range_um=range_um,
            plan=plan,
            coarse=coarse,
            fine=fine,
            aborted=aborted,
        )


__all__ = [
    "CameraControl",
    "EngineConfig",
    "ScanEngine",
    "ScanError",
    "StageControl",
    "TriggerTestResult",
]
